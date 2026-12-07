// POST {script} -> gọi GitHub Actions dựng video, trả về mã công việc.
const { REPO, WORKFLOW, checkAuth, gh, readJson } = require('./_lib');

module.exports = async (req, res) => {
  if (req.method !== 'POST') return res.status(405).end();
  if (!checkAuth(req, res)) return;
  const { script } = await readJson(req);
  if (!script || typeof script !== 'string' || script.length > 40000) {
    return res.status(400).json({ message: 'Kịch bản trống hoặc quá dài.' });
  }
  const job = new Date().toISOString().replace(/\D/g, '').slice(2, 14) + Math.random().toString(36).slice(2, 6);
  const b64 = Buffer.from(script, 'utf8').toString('base64');
  if (b64.length > 60000) return res.status(400).json({ message: 'Kịch bản quá dài.' });
  const r = await gh(`/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: 'POST',
    body: JSON.stringify({ ref: 'main', inputs: { job_id: job, script_b64: b64, script: '' } }),
  });
  if (r.status !== 204) {
    const t = await r.text();
    return res.status(502).json({ message: `GitHub từ chối (${r.status}): ${t.slice(0, 300)}` });
  }
  res.json({ job });
};
