import type { AttachedDocument, UiAction } from "../types";
import quotationTemplateJsx from "../../../../../template_storage/quotation/Chunpak Engineering Consultancy, Quotation.jsx?raw";

const HARDCODED_TEMPLATE_JSX = quotationTemplateJsx;

const OPEN_CREATE_TEMPLATE_STATE_KEY = "openCreateTemplate";

export function isTemplateCreateUiAction(uiAction?: UiAction | null): boolean {
  if (!uiAction) return false;

  return (
    uiAction.type === "navigate" &&
    uiAction.path === "/library" &&
    Boolean(uiAction.state?.[OPEN_CREATE_TEMPLATE_STATE_KEY])
  );
}

export function buildFallbackTemplateDocument(): AttachedDocument {
  const createdAt = Date.now();

  return {
    id: `fallback-template-preview-${createdAt}`,
    name: "Template Preview (Fallback)",
    jsxCode: HARDCODED_TEMPLATE_JSX,
    docType: "quotation",
  };
}
