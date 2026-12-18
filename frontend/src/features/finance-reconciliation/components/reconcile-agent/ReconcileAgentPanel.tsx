import { useEffect, useRef, useState } from "react";
import {
  buildPreParseMessages,
  buildConfirmationMessages,
  buildResultMessages,
  PROCESSING_MESSAGE,
  CONFIRM_QUICK_REPLY,
} from "./reconcileAgentScript";
import { parseStatement, reconcileStatement } from "../../services/reconcileApi";
import { useReconcileSessionStore } from "../../state/reconcileSessionStore";
import { getReconcileExceptionsContext } from "../../utils/reconcileChatContext";
import type { ReconciliationResult } from "../../types/reconciliationResult";
import { AgentPanelShell } from "../../../chat/components/agent-panel/AgentPanelShell";
import { AgentComposer } from "../../../chat/components/agent-panel/AgentComposer";
import {
  AgentBubble,
  UserBubble,
  FileAttachmentBubble,
  ToolCallCard,
} from "../../../chat/components/agent-panel/bubbles";
import {
  callAgentOrchestrator,
  sendHumanFeedback,
} from "../../../../services/agentOrchestratorService";
import { getActiveFinanceContext } from "../../../../state/financeContextStore";

const STEP_DELAY_MS = 1000;
const TOOL_CALL_DELAY_MS = 1300;

type Phase = "intro" | "parsing" | "error" | "awaiting" | "processing";

interface FreeChatMessage {
  role: "user" | "agent";
  text: string;
}

export function ReconcileAgentPanel() {
  const activeFile = useReconcileSessionStore((s) => s.activeFile);
  const extraction = useReconcileSessionStore((s) => s.extraction);
  const setExtraction = useReconcileSessionStore((s) => s.setExtraction);
  const setParsedFile = useReconcileSessionStore((s) => s.setParsedFile);
  const setSessionReconciliationResult = useReconcileSessionStore((s) => s.setReconciliationResult);
  const setStage = useReconcileSessionStore((s) => s.setStage);
  const clearSession = useReconcileSessionStore((s) => s.clearSession);

  const [phase, setPhase] = useState<Phase>("intro");
  const [visiblePreParseCount, setVisiblePreParseCount] = useState(0);
  const [parseErrorMsg, setParseErrorMsg] = useState<string | null>(null);
  const [confirmedText, setConfirmedText] = useState<string | null>(null);
  const [declineAck, setDeclineAck] = useState<string | null>(null);
  const [reconcileResult, setReconcileResult] = useState<ReconciliationResult | null>(null);
  const [reconcileErrorMsg, setReconcileErrorMsg] = useState<string | null>(null);
  const [visibleResultCount, setVisibleResultCount] = useState(0);
  const [draft, setDraft] = useState("");
  // Free-form conversation with the real orchestrator (after the scripted flow).
  const [chatMessages, setChatMessages] = useState<FreeChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatWaitingFeedback, setChatWaitingFeedback] = useState(false);
  const listRef = useRef<HTMLDivElement>(null);
  const resultTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  // Auto-play the pre-parse messages, then call the real parser, then wait for
  // real user input at the confirmation step.
  useEffect(() => {
    // A new file replaces any in-flight session — drop any pending result timers
    // from a previous confirmation so they can't bleed into the new one.
    resultTimersRef.current.forEach(clearTimeout);
    resultTimersRef.current = [];

    // Remount with an already-parsed file (user navigated away and back):
    // restore the finished transcript instead of resetting the session — the
    // store still holds the extraction/result, so no replay and no re-parse.
    const session = useReconcileSessionStore.getState();
    if (activeFile && activeFile === session.parsedFile && session.extraction) {
      setVisiblePreParseCount(buildPreParseMessages(activeFile).length);
      if (session.reconciliationResult) {
        setConfirmedText(CONFIRM_QUICK_REPLY);
        setReconcileResult(session.reconciliationResult);
        setVisibleResultCount(buildResultMessages(session.reconciliationResult).length);
        setPhase("processing");
      } else {
        setPhase("awaiting");
      }
      return;
    }

    setPhase("intro");
    setVisiblePreParseCount(0);
    setParseErrorMsg(null);
    setConfirmedText(null);
    setDeclineAck(null);
    setReconcileResult(null);
    setReconcileErrorMsg(null);
    setVisibleResultCount(0);
    setDraft("");
    setChatMessages([]);
    setChatLoading(false);
    setChatWaitingFeedback(false);

    if (!activeFile) return;

    // Fresh file: clear any prior parse/result and enter the `parsing` stage.
    // The route guard moves us to the workspace loading view.
    setExtraction(null);
    setParsedFile(null);
    setSessionReconciliationResult(null);
    setStage("parsing");

    let cancelled = false;
    const preParseMessages = buildPreParseMessages(activeFile);
    const timers: ReturnType<typeof setTimeout>[] = [];

    let cumulativeDelay = 0;
    preParseMessages.forEach((_, index) => {
      cumulativeDelay += STEP_DELAY_MS;
      timers.push(
        setTimeout(() => setVisiblePreParseCount(index + 1), cumulativeDelay)
      );
    });

    timers.push(
      setTimeout(async () => {
        if (cancelled) return;
        setPhase("parsing");
        try {
          const result = await parseStatement(activeFile);
          if (cancelled) return;
          setExtraction(result);
          setParsedFile(activeFile);
          setStage("imported");
          setPhase("awaiting");
          // The workspace loading view now swaps to the real imported table.
        } catch (err) {
          if (cancelled) return;
          setParseErrorMsg(
            err instanceof Error
              ? err.message
              : "Sorry — I couldn't read that statement. Try a different file."
          );
          setPhase("error");
          // Back to the upload page (via the guard) so the user can retry.
          setStage("error");
        }
      }, cumulativeDelay)
    );

    return () => {
      cancelled = true;
      timers.forEach(clearTimeout);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeFile]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [visiblePreParseCount, phase, confirmedText, visibleResultCount, chatMessages, chatLoading]);

  const handleConfirmSend = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || phase !== "awaiting" || !extraction) return;

    setConfirmedText(trimmed);
    setDraft("");
    setPhase("processing");
    setVisibleResultCount(0);
    setReconcileErrorMsg(null);
    // Enter the `reconciling` stage — the workspace shows the skeleton board.
    setStage("reconciling");

    reconcileStatement(extraction)
      .then((result) => {
        setReconcileResult(result);
        const messages = buildResultMessages(result);
        const timers: ReturnType<typeof setTimeout>[] = [];
        let cumulativeDelay = 0;
        messages.forEach((message, index) => {
          cumulativeDelay +=
            message.kind === "tool-call" ? TOOL_CALL_DELAY_MS : STEP_DELAY_MS;
          timers.push(
            setTimeout(() => setVisibleResultCount(index + 1), cumulativeDelay)
          );
        });
        // The workspace board reveals only once the transcript above has fully
        // played out — until then it shows the skeleton loading state.
        timers.push(
          setTimeout(() => {
            setSessionReconciliationResult(result);
            setStage("reconciled");
          }, cumulativeDelay)
        );
        resultTimersRef.current = timers;
      })
      .catch((err) => {
        // Revert to the imported table so the user can retry from there.
        setStage("imported");
        setReconcileErrorMsg(
          err instanceof Error
            ? err.message
            : "Sorry — something went wrong while reconciling. Please try again."
        );
      });
  };

  // Free-form messages go to the real orchestrator, carrying the current
  // reconcile exceptions so the agent can create the missing docs.
  const handleFreeChatSend = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || chatLoading) return;

    setChatMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setDraft("");
    setChatLoading(true);

    try {
      const response = chatWaitingFeedback
        ? await sendHumanFeedback(trimmed, "orchestrator")
        : await callAgentOrchestrator(trimmed, {
            ...(getActiveFinanceContext() || {}),
            ...(getReconcileExceptionsContext() || {}),
          });
      setChatMessages((prev) => [
        ...prev,
        { role: "agent", text: String(response.message ?? "No response") },
      ]);
      setChatWaitingFeedback(response.needsHumanFeedback === true);
    } catch (err) {
      setChatMessages((prev) => [
        ...prev,
        {
          role: "agent",
          text: `Error: ${err instanceof Error ? err.message : "Failed to reach the agent"}`,
        },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  const handleDecline = () => {
    if (phase !== "awaiting") return;
    setDeclineAck("No problem — reconcile whenever you're ready.");
  };

  const handleNew = () => {
    // Reset to the `empty` stage — the route guard returns us to the upload page.
    clearSession();
  };

  if (!activeFile) return null;

  const preParseMessages = buildPreParseMessages(activeFile).slice(0, visiblePreParseCount);
  const confirmationMessages = extraction ? buildConfirmationMessages(extraction) : [];
  const resultMessages = reconcileResult
    ? buildResultMessages(reconcileResult).slice(0, visibleResultCount)
    : [];
  const isAwaiting = phase === "awaiting";
  const isProcessing = phase === "processing";
  const showConfirmPills = isAwaiting && !declineAck;
  // Free-form chat opens up once the scripted flow has finished (result shown,
  // declined, or errored) — never during the confirm step itself.
  const freeChatEnabled =
    Boolean(reconcileResult) || Boolean(declineAck) || Boolean(reconcileErrorMsg) || phase === "error";
  const composerEnabled = isAwaiting || freeChatEnabled;

  return (
    <AgentPanelShell
      listRef={listRef}
      onNew={handleNew}
      composer={
        <AgentComposer
          draft={draft}
          onDraftChange={setDraft}
          onSend={isAwaiting ? handleConfirmSend : handleFreeChatSend}
          disabled={!composerEnabled}
          loading={chatLoading}
          placeholder={isAwaiting ? "Type your reply..." : "Message Omni-Agent..."}
        />
      }
    >
      {preParseMessages.map((message, index) => {
        switch (message.kind) {
          case "agent-text":
            return <AgentBubble key={`pre-${index}`} text={message.en} />;
          case "file-attachment":
            return (
              <FileAttachmentBubble
                key={`pre-${index}`}
                fileName={message.fileName}
                subtitle={message.subtitle}
              />
            );
          default:
            return null;
        }
      })}

      {phase === "error" && parseErrorMsg && <AgentBubble text={parseErrorMsg} />}

      {confirmationMessages.map((message, index) =>
        message.kind === "agent-text" ? (
          <AgentBubble key={`conf-${index}`} text={message.en} />
        ) : null
      )}

      {showConfirmPills && (
        <div className="ml-9 flex items-center gap-2">
          <button
            type="button"
            onClick={() => handleConfirmSend(CONFIRM_QUICK_REPLY)}
            className="rounded-full bg-[#F5F4F9] px-3 py-1.5 text-sm font-medium text-[#7B52AE] hover:bg-[#EDEAF7]"
          >
            {CONFIRM_QUICK_REPLY} 開始對帳
          </button>
          <button
            type="button"
            onClick={handleDecline}
            className="rounded-full border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50"
          >
            Not now
          </button>
        </div>
      )}

      {declineAck && <AgentBubble text={declineAck} />}

      {confirmedText && <UserBubble text={confirmedText} />}

      {(isProcessing || reconcileResult) && <AgentBubble text={PROCESSING_MESSAGE.en} />}

      {reconcileErrorMsg && <AgentBubble text={reconcileErrorMsg} />}

      {resultMessages.map((message, index) => {
        switch (message.kind) {
          case "agent-text":
            return <AgentBubble key={`result-${index}`} text={message.en} />;
          case "tool-call":
            return (
              <ToolCallCard
                key={`result-${index}`}
                label={message.label}
                result={message.result}
              />
            );
          default:
            return null;
        }
      })}

      {chatMessages.map((message, index) =>
        message.role === "user" ? (
          <UserBubble key={`chat-${index}`} text={message.text} />
        ) : (
          <AgentBubble key={`chat-${index}`} text={message.text} />
        )
      )}
    </AgentPanelShell>
  );
}
