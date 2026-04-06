import { useState, useEffect } from 'react';
import { fetchWorkspaceStatus, applyWorkspaceStatus } from '../services/workspaceService';

/**
 * Calculate progress percentage for a setup item
 */
function calculateItemProgress(settings) {
  if (!settings || settings.length === 0) return 0;

  // Filter settings that count toward progress
  const countableSettings = settings.filter(setting =>
    setting.type === 'upload' || setting.type === 'checkpoint'
  );

  if (countableSettings.length === 0) return 0;

  // Count completed settings
  const completedSettings = countableSettings.filter(setting =>
    setting.status === 'done'
  );

  // Calculate percentage
  return Math.round((completedSettings.length / countableSettings.length) * 100);
}

/**
 * Load progress from localStorage
 */
function loadProgress() {
  try {
    const stored = localStorage.getItem('workspace-setup-progress');
    if (!stored) return null;
    return JSON.parse(stored);
  } catch (error) {
    console.error('Failed to load progress:', error);
    return null;
  }
}

/**
 * Apply saved progress to setup items
 */
function mergeProgress(items, savedData) {
  if (!savedData || !savedData.items) return items;

  return items.map(item => {
    const savedItem = savedData.items[item.id];
    if (!savedItem) return item;

    return {
      ...item,
      settings: item.settings.map(setting => {
        const key = setting.label.toLowerCase().replace(/\s+/g, '_');
        const savedSetting = savedItem.settings?.[key];

        if (!savedSetting) return setting;

        // Merge saved data based on type
        if (setting.type === 'upload' || setting.type === 'checkpoint') {
          return { ...setting, ...savedSetting };
        } else if (setting.type === 'toggle') {
          return { ...setting, enabled: savedSetting.enabled ?? setting.enabled };
        } else if (setting.type === 'select') {
          return { ...setting, selected: savedSetting.selected ?? setting.selected };
        }

        return setting;
      })
    };
  });
}

/**
 * Compute total progress from items array
 */
function computeTotalProgress(items) {
  const withProgress = items.map(item => calculateItemProgress(item.settings));
  return Math.round(withProgress.reduce((sum, p) => sum + p, 0) / items.length);
}

/**
 * Build localStorage-compatible data structure from items and save it
 */
function saveProgressFromItems(items) {
  const data = {
    version: "1.0",
    lastUpdated: new Date().toISOString(),
    items: {}
  };

  items.forEach(item => {
    data.items[item.id] = { settings: {} };
    item.settings.forEach(setting => {
      const key = setting.label.toLowerCase().replace(/\s+/g, '_');
      if (setting.type === 'upload') {
        data.items[item.id].settings[key] = {
          status: setting.status,
          summary: setting.summary || null,
          uploadCount: setting.uploadCount,
        };
      } else if (setting.type === 'checkpoint') {
        data.items[item.id].settings[key] = {
          status: setting.status,
          summary: setting.summary || null,
        };
      }
    });
  });

  localStorage.setItem('workspace-setup-progress', JSON.stringify(data));
  window.dispatchEvent(new Event('workspaceProgressUpdated'));
}

// Must match WorkspaceSetupPreview SETUP_ITEMS (countable types: upload, checkpoint)
const SETUP_ITEMS = [
  {
    id: "job_registry",
    settings: [
      { type: "upload", label: "Upload job list", status: "pending" },
      { type: "checkpoint", label: "Auto-detect patterns", status: "pending" },
    ],
  },
  {
    id: "quotation",
    settings: [
      { type: "upload", label: "Upload quotation template", status: "pending" },
      { type: "checkpoint", label: "Auto-numbering", status: "pending" },
      { type: "checkpoint", label: "Currency", status: "pending" },
    ],
  },
  {
    id: "invoice",
    settings: [
      { type: "upload", label: "Upload invoice template", status: "pending" },
    ],
  },
  {
    id: "receipt",
    settings: [
      { type: "upload", label: "Upload receipt template", status: "pending" },
    ],
  },
  {
    id: "bankbook",
    settings: [
      { type: "upload", label: "Upload bankbook sample", status: "pending" },
    ],
  },
  {
    id: "expenditure_revenue",
    settings: [
      { type: "upload", label: "Upload chart of accounts", status: "pending" },
    ],
  },
];

/**
 * Custom hook to get workspace setup progress
 * @returns {number} Progress percentage (0-100)
 */
export function useWorkspaceProgress() {
  // Change 6: Lazy initializer — read localStorage synchronously to avoid
  // flashing 0% on first render when data already exists.
  const [progress, setProgress] = useState(() => {
    const savedData = loadProgress();
    if (!savedData) return 0;
    const itemsWithSavedProgress = mergeProgress(SETUP_ITEMS, savedData);
    return computeTotalProgress(itemsWithSavedProgress);
  });

  useEffect(() => {
    const calculateProgress = () => {
      const savedData = loadProgress();
      const itemsWithSavedProgress = mergeProgress(SETUP_ITEMS, savedData);
      setProgress(computeTotalProgress(itemsWithSavedProgress));
    };

    // Initial calculation
    calculateProgress();

    // Change 5: Backend fallback — if localStorage is empty (fresh browser),
    // fetch from the backend API and seed localStorage so the sidebar shows
    // correct progress even before the user visits the Workflow setup page.
    const savedData = loadProgress();
    if (!savedData) {
      fetchWorkspaceStatus()
        .then((status) => {
          const { items, changed } = applyWorkspaceStatus(SETUP_ITEMS, status);
          if (changed) {
            saveProgressFromItems(items);
            // Event dispatched by saveProgressFromItems triggers calculateProgress
          }
        })
        .catch((err) => {
          console.warn('useWorkspaceProgress: backend fallback failed:', err.message);
        });
    }

    // Listen for storage changes (when WorkspaceSetupPreview updates)
    const handleStorageChange = (e) => {
      if (e.key === 'workspace-setup-progress') {
        calculateProgress();
      }
    };

    window.addEventListener('storage', handleStorageChange);

    // Also listen for custom event (for same-tab updates)
    window.addEventListener('workspaceProgressUpdated', calculateProgress);

    return () => {
      window.removeEventListener('storage', handleStorageChange);
      window.removeEventListener('workspaceProgressUpdated', calculateProgress);
    };
  }, []);

  return progress;
}
