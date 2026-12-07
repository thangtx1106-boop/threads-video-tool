// POST {job} -> hủy lần chạy đang dựng video.
const { REPO, WORKFLOW, checkAuth, gh, readJson } = require('./_lib');

module.exports = async (req, res) => {
  if (req.method !== 'POST') return res.status(405).end();
  if (!checkAuth(req, res)) return;
  const { job } = await readJson(req);
  const id = String(job || '').replace(/[^a-z0-9]/gi, '');
  const r = await gh(`/repos/${REPO}/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=20`);
  const run = ((await r.json()).workflow_runs || []).find((x) => (x.display_title || '').includes(id));
  if (!run) return res.status(404).json({ message: 'Chưa thấy lần chạy để dừng.' });
  const c = await gh(`/repos/${REPO}/actions/runs/${run.id}/cancel`, { method: 'POST' });
  res.status(c.ok ? 200 : 502).json({ ok: c.ok });
};
