// What Project Owl's map shows at each town centre, day by day, read with the same engine the page uses -> towns-history.json
const fs = require('fs'), path = require('path');
global.window = global;
const dir = __dirname;
require(path.join(dir, 'ukraine-front.js'));
const H = window.apUaFront.History(JSON.parse(fs.readFileSync(path.join(dir, 'ukraine-front.json'), 'utf8')));
const towns = JSON.parse(fs.readFileSync(path.join(__dirname, 'towns.json'), 'utf8'));
const out = {};
for (const [n, [lat, lon]] of Object.entries(towns)) {
  out[n] = H.history(lat, lon).map(c => [H.date(c[0]), c[1] || '-']);
  console.log(n.padEnd(17), out[n].map(c => c[0] + ' ' + c[1]).join(' | ').slice(0, 260));
}
fs.writeFileSync(path.join(__dirname, 'towns-history.json'), JSON.stringify(out));
