import { create } from "zustand";

export type WizardStep = 'welcome' | 'connect' | 'templates' | 'preferences' | 'complete';

interface WorkflowWizardState {
  currentStep: WizardStep;
  completedSteps: Set<WizardStep>;
  stepData: {
    welcome?: { acknowledged: boolean };
    connect?: { source: string | null; connected: boolean };
    templates?: { selectedTemplates: string[] };
    preferences?: { notifications: boolean; autoSync: boolean };
  };

  setCurrentStep: (step: WizardStep) => void;
  markStepComplete: (step: WizardStep) => void;
  updateStepData: (step: WizardStep, data: any) => void;
  resetWizard: () => void;
}

export const useWorkflowWizardStore = create<WorkflowWizardState>((set) => ({
  currentStep: 'welcome',
  completedSteps: new Set(),
  stepData: {},

  setCurrentStep: (step) => set({ currentStep: step }),
  markStepComplete: (step) => set((state) => ({
    completedSteps: new Set(state.completedSteps).add(step)
  })),
  updateStepData: (step, data) => set((state) => ({
    stepData: { ...state.stepData, [step]: { ...state.stepData[step], ...data } }
  })),
  resetWizard: () => set({
    currentStep: 'welcome',
    completedSteps: new Set(),
    stepData: {}
  })
}));
