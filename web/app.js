const board = document.querySelector("#board");
const refreshBtn = document.querySelector("#refresh");

const pad = (n) => String(n).padStart(2, "0");
const balls = (nums, cls = "") =>
  nums.map((n) => `<span class="ball ${cls}">${pad(n)}</span>`).join("");

function money(n) {
  return `${n.toLocaleString("zh-CN")} 元`;
}

function panel(game) {
  const hot = game.plans.find((p) => p.keep === 7);
  const rows = game.plans
    .map((p) => {
      const drag = p.drag.length
        ? `<div class="line"><span class="k">拖</span><div class="balls">${balls(p.drag, "sm")}</div></div>`
        : "";
      return `<article class="plan">
        <div class="plan-head"><strong>${p.keep}码</strong><span class="cost">${p.bets} 注 · ${money(p.cost)}</span></div>
        <div class="line"><span class="k">${p.keep === 7 ? "号" : "胆"}</span><div class="balls">${balls(p.dan, "sm")}</div></div>
        ${drag}
      </article>`;
    })
    .join("");

  const maxScore = game.ranked[0]?.score || 1;
  const bars = game.ranked
    .map(
      (row) => `<div class="bar-row">
        <span>${pad(row.n)}</span>
        <div class="track"><div class="fill" style="width:${Math.round((row.score / maxScore) * 100)}%"></div></div>
        <span>${row.c30}</span>
      </div>`
    )
    .join("");

  const recent = game.recent
    .map(
      (row) => `<tr>
        <td>${row.issue.slice(4)}期<br>${row.date.slice(5)}</td>
        <td><div class="balls">${balls(row.red, "sm")}<span class="plus">+</span>${balls([row.blue], "sm blue")}</div></td>
      </tr>`
    )
    .join("");

  const shape = game.shape;
  const rule = game.shapeRule;
  const zoneText = shape.zones
    .map((count, i) => `${shape.zoneLabels[i]} ${count}个`)
    .join(" · ");

  return `<section class="panel">
    <header>
      <h2>${game.name}</h2>
      <span class="schedule">${game.schedule}</span>
    </header>
    <div class="meta"><span>下期 <strong>${game.next.issue}</strong></span><span>${game.next.date} ${game.next.weekday}</span></div>
    <div class="meta"><span>最新 ${game.latest.issue}</span><span>${game.latest.date}</span></div>
    <p class="label">7码主推 · 特别号 ${pad(game.special)}</p>
    <div class="balls">${balls(hot.dan)}<span class="plus">+</span>${balls([game.special], "blue")}</div>
    <p class="label">胆拖 · 7 到 3 码</p>
    <div class="plans">${rows}</div>
    <p class="label">形态参考 · 1 注 2 元</p>
    <div class="balls">${balls(shape.numbers)}</div>
    <p class="schedule">${shape.odd} 奇 ${shape.even} 偶 · 和值 ${shape.sum} · ${zoneText} · 与上期重复 ${shape.overlap} 个。近 100 期常见为 ${rule.odd} 个奇数、和值 ${rule.sumLow}–${rule.sumHigh}、区间 ${rule.zones.join("-")}。</p>
    <p class="label">热号 · 近 30 期出现次数</p>
    <div class="bars">${bars}</div>
    <p class="label">近 8 期 · 蓝球为特别号</p>
    <table class="recent"><tbody>${recent}</tbody></table>
    <p class="schedule">全中是 ${game.combos.toLocaleString("zh-CN")} 注里的 1 注。样本 ${game.draws} 期，读取于 ${game.updated}。</p>
  </section>`;
}

async function load(refresh) {
  refreshBtn.disabled = true;
  board.innerHTML = '<p class="loading">正在读取近 300 期开奖…</p>';
  try {
    const res = await fetch(`/api/both${refresh ? "?refresh=1" : ""}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "读取失败");
    const order = ["fj36x7", "fj31x7"];
    const html = order
      .filter((id) => data.games[id])
      .map((id) => panel(data.games[id]))
      .join("");
    const errs = Object.entries(data.errors || {})
      .map(([id, msg]) => `<p class="error">${id}：${msg}</p>`)
      .join("");
    board.innerHTML = `<div class="grid">${html}</div>${errs}`;
  } catch (err) {
    board.innerHTML = `<p class="error">没有读到开奖数据。${err.message}</p>`;
  } finally {
    refreshBtn.disabled = false;
  }
}

refreshBtn.addEventListener("click", () => load(true));
load(false);
