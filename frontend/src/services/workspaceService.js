const FLASK_API_BASE_URL = import.meta.env.VITE_FLASK_API_BASE_URL || 'http://localhost:5001';

/**
 * Fetch consolidated workspace setup status from backend.
 * Reads job_storage/ and template_storage/ on disk.
 *
 * @returns {Promise<{job_registry: Object, templates: Object}>}
 */
export async function fetchWorkspaceStatus() {
  const res = await fetch(`${FLASK_API_BASE_URL}/api/workspace/status`);
  if (!res.ok) {
    throw new Error(`Failed to fetch workspace status (${res.status})`);
  }
  return res.json();
}

/**
 * Map backend workspace status onto an array of setup items.
 * Marks uploads/checkpoints as "done" when the backend reports data on disk.
 *
 * @param {Array} baseItems - Array of setup item objects (from SETUP_ITEMS)
 * @param {Object} status - Response from GET /api/workspace/status
 * @returns {{ items: Array, changed: boolean }}
 */
export function applyWorkspaceStatus(baseItems, status) {
  let changed = false;

  const items = baseItems.map((item) => {
    // ── Job Registry ──
    if (item.id === 'job_registry' && status.job_registry?.has_pattern) {
      const pattern = status.job_registry.patterns[0];
      if (!pattern) return item;

      const updatedSettings = item.settings.map((setting) => {
        if (setting.status === 'done') return setting;

        if (setting.type === 'upload' && setting.label === 'Upload job list') {
          changed = true;
          const summary = `${pattern.job_count} job${pattern.job_count !== 1 ? 's' : ''}, ${pattern.total_items} item${pattern.total_items !== 1 ? 's' : ''}`;
          return { ...setting, status: 'done', summary };
        }
        if (setting.type === 'checkpoint' && setting.label === 'Auto-detect patterns') {
          changed = true;
          return { ...setting, status: 'done', summary: pattern.format_pattern };
        }
        return setting;
      });
      return { ...item, settings: updatedSettings };
    }

    // ── Template doc types (quotation, invoice, receipt, etc.) ──
    const tpl = status.templates?.[item.id];
    if (tpl && tpl.templates?.length > 0) {
      const updatedSettings = item.settings.map((setting) => {
        if (setting.status === 'done') return setting;

        if (setting.type === 'upload') {
          changed = true;
          const names = tpl.templates.map((t) => t.name).join(', ');
          return { ...setting, status: 'done', summary: names, uploadCount: tpl.templates.length };
        }

        if (setting.type === 'checkpoint' && setting.label === 'Auto-numbering' && tpl.numbering?.pattern) {
          changed = true;
          return { ...setting, status: 'done', summary: tpl.numbering.pattern };
        }

        if (setting.type === 'checkpoint' && setting.label === 'Currency' && tpl.currency) {
          changed = true;
          return { ...setting, status: 'done', summary: tpl.currency };
        }

        return setting;
      });
      return { ...item, settings: updatedSettings };
    }

    return item;
  });

  return { items, changed };
}
