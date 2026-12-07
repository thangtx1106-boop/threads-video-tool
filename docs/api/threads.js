// GET ?url=<link Threads> -> {handle, name, text}: lấy bài chính qua thẻ meta.
const { checkAuth } = require('./_lib');

const decode = (s) =>
  s.replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(+d))
    .replace(/&quot;/g, '"').replace(/&#039;|&apos;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');

module.exports = async (req, res) => {
  if (!checkAuth(req, res)) return;
  const url = String(req.query.url || '');
  if (!/^https:\/\/(www\.)?threads\.(net|com)\//.test(url)) {
    return res.status(400).json({ message: 'Link phải là bài viết trên threads.net hoặc threads.com.' });
  }
  try {
    const r = await fetch(url, {
      headers: {
        'User-Agent': 'facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)',
        'Accept-Language': 'vi-VN,vi;q=0.9',
      },
      redirect: 'follow',
    });
    const html = await r.text();
    const meta = (p) => {
      const m = html.match(new RegExp(`<meta[^>]+(?:property|name)="${p}"[^>]+content="([^"]*)"`)) ||
        html.match(new RegExp(`<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="${p}"`));
      return m ? decode(m[1]) : '';
    };
    const text = meta('og:description') || meta('description');
    const title = meta('og:title');
    const finalUrl = r.url || url;
    const hm = finalUrl.match(/\/@([\w.]+)/) || title.match(/@([\w.]+)/);
    if (!text) return res.status(422).json({ message: 'Threads không trả nội dung cho link này. Hãy dán nội dung bằng tay.' });
    res.json({ handle: hm ? hm[1] : 'nguoidung', name: title.replace(/\s*\(@[\w.]+\).*$/, ''), text });
  } catch (e) {
    res.status(502).json({ message: 'Không mở được link: ' + e.message });
  }
};
