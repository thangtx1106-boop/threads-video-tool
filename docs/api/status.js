// GET ?job=... -> trạng thái lần chạy, các bước (làm nhật ký) và link tải khi xong.
const { REPO, WORKFLOW, checkAuth, gh } = require('./_lib');

module.exports = async (req, res) => {
  if (!checkAuth(req, res)) return;
  const job = String(req.query.job || '').replace(/[^a-z0-9]/gi, '');
  if (!job) return res.status(400).json({ message: 'Thiếu mã công việc.' });
  const r = await gh(`/repos/${REPO}/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=20`);
  const data = await r.json();
  const run = (data.workflow_runs || []).find((x) => (x.display_title || x.name || '').includes(job));
  if (!run) return res.json({ state: 'queued', steps: [] });
  const jr = await gh(`/repos/${REPO}/actions/runs/${run.id}/jobs`);
  const jobs = (await jr.json()).jobs || [];
  const steps = (jobs[0] && jobs[0].steps ? jobs[0].steps : [])
    .filter((s) => !/^(Set up job|Complete job|Post )/.test(s.name))
    .map((s) => ({ name: s.name, status: s.status, conclusion: s.conclusion, started: s.started_at, done: s.completed_at }));
  const out = { state: run.status, conclusion: run.conclusion, url: run.html_url, steps, files: [] };
  if (run.status === 'completed' && run.conclusion === 'success') {
    const rel = await gh(`/repos/${REPO}/releases/tags/web-${job}`);
    if (rel.ok) {
      const j = await rel.json();
      for (const a of j.assets || []) {
        // link tải tạm thời (vài phút) của GitHub, không cần đăng nhập
        const d = await gh(`/repos/${REPO}/releases/assets/${a.id}`, {
          headers: { Accept: 'application/octet-stream' },
          redirect: 'manual',
        });
        out.files.push({ name: a.name, size: a.size, url: d.headers.get('location') || a.browser_download_url });
      }
    }
  }
  res.setHeader('Cache-Control', 'no-store');
  res.json(out);
};
