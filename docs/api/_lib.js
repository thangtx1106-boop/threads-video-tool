// Hàm dùng chung cho các API của trang web (chạy trên Vercel).
const REPO = process.env.REPO || 'thangtx1106-boop/threads-video-tool';
const WORKFLOW = 'make-video.yml';

function configured() {
  return Boolean(process.env.GITHUB_TOKEN && process.env.APP_PASSWORD);
}

function checkAuth(req, res) {
  if (!configured()) {
    res.status(503).json({ error: 'not_configured', message: 'Chưa cài GITHUB_TOKEN và APP_PASSWORD trên Vercel.' });
    return false;
  }
  const key = req.headers['x-app-key'] || '';
  if (key !== process.env.APP_PASSWORD) {
    res.status(401).json({ error: 'bad_password', message: 'Sai mật khẩu.' });
    return false;
  }
  return true;
}

async function gh(path, opts = {}) {
  const r = await fetch(`https://api.github.com${path}`, {
    ...opts,
    redirect: opts.redirect || 'follow',
    headers: {
      Authorization: `Bearer ${process.env.GITHUB_TOKEN}`,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'threads-video-tool',
      ...(opts.headers || {}),
    },
  });
  return r;
}

async function readJson(req) {
  if (req.body && typeof req.body === 'object') return req.body;
  if (typeof req.body === 'string') return JSON.parse(req.body || '{}');
  const chunks = [];
  for await (const c of req) chunks.push(c);
  return JSON.parse(Buffer.concat(chunks).toString('utf8') || '{}');
}

module.exports = { REPO, WORKFLOW, configured, checkAuth, gh, readJson };
