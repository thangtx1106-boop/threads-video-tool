const { configured } = require('./_lib');
module.exports = (req, res) => res.json({ ready: configured() });
