/* Question Bank difficulty runner (used for the 3 Dec 2026 pass; the live copy also walked every item of a batch
 * and kept unseen codes, because the bank shuffles item order between launches, and used plain setTimeout,
 * because the page blocks blob Workers).
 * Paste into the console of the bank's report page (the page with the Easy/Medium/Hard filter), or inject it with a browser tool.
 * Needs window.testWindow: a review window opened from the report page by a real click.
 * Runs every (difficulty × section) review batch back to back in that window and records which bank
 * question codes belong to each difficulty. Progress shows in a bar at the top right of the page.
 *
 * Handles: exact question counts (retries with the count the bank asks for), stuck Next (retries, then
 * relaunches the batch and fast-forwards), signed-out sessions (pauses, shows a message, resumes when you
 * sign back in), end of a batch (never presses Exit; just moves on), resume after a page reload (finished
 * batches are kept in localStorage), and a results file downloaded at the end.
 */
(() => {
  if (window.__RUN && window.__RUN.alive) { console.log('runner already running'); return; }
  const BATCHES = [
    ['E_Q', 'E', 1, 1088, 123], ['E_V', 'E', 1, 1305, 186], ['E_D', 'E', 1, 841, 60],
    ['M_Q', 'M', 2, 1088, 124], ['M_V', 'M', 2, 1305, 176], ['M_D', 'M', 2, 841, 68],
    ['H_Q', 'H', 3, 1088, 122], ['H_V', 'H', 3, 1305, 170], ['H_D', 'H', 3, 841, 67],
  ];
  const REV = location.origin + '/starttest2/13.2/' + jsondata_reviewtable.reviewitems;
  const S = (window.__RUN = { alive: true, status: 'starting', batch: '', n: 0, total: 0, done: 0, t0: Date.now(), log: [], signedOut: false });
  const note = (m) => { S.log.push(new Date().toLocaleTimeString() + ' ' + m); if (S.log.length > 60) S.log.shift(); };

  // ---- timing: setTimeout in a visible tab, MessageChannel spinning in a hidden one (hidden timers are throttled)
  // Worker timers keep running at full rate in a background tab, without busy-spinning the page.
  const wk = new Worker(URL.createObjectURL(new Blob(['onmessage=e=>setTimeout(()=>postMessage(e.data[0]),e.data[1])'], { type: 'text/javascript' })));
  const waits = new Map(); let wid = 0;
  wk.onmessage = (e) => { const r = waits.get(e.data); waits.delete(e.data); if (r) r(); };
  const sleep = (ms) => new Promise((r) => { const id = ++wid; waits.set(id, r); wk.postMessage([id, ms]); });

  // ---- progress bar
  const ui = document.createElement('div');
  ui.id = '__runui';
  ui.style.cssText = 'position:fixed;top:8px;right:8px;z-index:2147483647;background:#101820;color:#fff;font:13px/1.4 -apple-system,Helvetica,sans-serif;padding:10px 12px;border-radius:8px;width:330px;box-shadow:0 2px 10px rgba(0,0,0,.4)';
  document.body.appendChild(ui);
  const render = () => {
    const total = BATCHES.reduce((a, b) => a + b[4], 0);
    const doneItems = S.done + S.n;
    const pct = Math.min(100, Math.round((doneItems / total) * 100));
    const mins = (Date.now() - S.t0) / 60000;
    const rate = mins > 0.5 ? S.sessionItems / mins : 0;
    const eta = rate > 0 ? Math.round((total - doneItems) / rate) : '?';
    ui.innerHTML = `<b>Bank difficulty pass</b> &nbsp; ${pct}%<div style="background:#334;border-radius:4px;height:8px;margin:6px 0"><div style="background:${S.signedOut ? '#e6a700' : '#37c871'};height:8px;border-radius:4px;width:${pct}%"></div></div>`
      + `Batch ${S.batch} &nbsp; ${S.n}/${S.total} &nbsp; (${doneItems}/${total} overall)<br>Status: <b style="color:${S.signedOut ? '#ffcf4d' : '#9ef0be'}">${S.status}</b><br>`
      + `${rate ? rate.toFixed(1) + ' items/min, about ' + eta + ' min left' : ''}`
      + `<div style="color:#aab;font-size:11px;margin-top:4px">${S.log.slice(-3).join('<br>')}</div>`;
    document.title = `[${pct}%${S.signedOut ? ' SIGN IN' : ''}] bank difficulty`;
    localStorage.setItem('__runhb', JSON.stringify({ t: Date.now(), pct, status: S.status, batch: S.batch, n: S.n, total: S.total }));
  };
  setInterval(render, 2000);
  S.sessionItems = 0;

  // ---- helpers for reading the review frames
  const load = (k) => { try { return JSON.parse(localStorage.getItem('diff_' + k) || 'null'); } catch (e) { return null; } };
  const save = (k, done, codes) => localStorage.setItem('diff_' + k, JSON.stringify({ done, codes }));
  const W = window.testWindow;
  const readable = () => { try { void W.location.host; return !W.closed && !W.__old && !!W.document && !!W.document.body; } catch (e) { return false; } };
  const exam = () => { try { return W.document.getElementById('ExamIframe').contentWindow; } catch (e) { return null; } };
  const code = (fr) => { try { const x = exam(fr).document.getElementById('ReviewDisplayFrame').contentDocument; const c = x.querySelector('input[name=CurrentItems]'); return c ? c.value : null; } catch (e) { return null; } };
  const counter = (fr) => { try { const m = (exam(fr).document.querySelector('#QuestionNumber,#infoText').innerText || '').replace(/\s+/g, '').match(/(\d+)of(\d+)/); return m ? [+m[1], +m[2]] : null; } catch (e) { return null; } };
  const pageText = () => { try { return W.document.body.innerText || ''; } catch (e) { return ''; } };
  const press = (fr, how) => { const w = exam(fr); if (!w) return; try { if (how === 1) w.document.getElementById('Next').click(); else w.processAction('Next'); } catch (e) { /* ignore */ } };

  const launch = (d, liid, ct) => { try { W.__old = 1; } catch (e) { /* cross-origin */ } W.location.href = REV + `&d=${d}&c=0&a=0&liid=${liid}&s=2&ct=${ct}`; return { remove() {} }; };

  // Wait until the first item shows, or report a problem: 'ok' | 'signedout' | 'count:<A>,<B>' | 'timeout'
  const ready = async (fr) => {
    await sleep(2500);
    const t0 = Date.now();
    while (Date.now() - t0 < 90000) {
      if (!readable(fr)) { if (Date.now() - t0 > 15000) return 'signedout'; }
      else {
        const txt = pageText(fr);
        const m = txt.match(/Expected\s+(\d+)\s+and\s+got\s+(\d+)/);
        if (m) return 'count:' + m[1] + ',' + m[2];
        if (/Log in to Your Account|Welcome Back/i.test(txt)) return 'signedout';
        if (code(fr) && counter(fr)) return 'ok';
      }
      await sleep(300);
    }
    return 'timeout';
  };

  // Collect all codes of one batch. Returns codes (complete or not) and ok flag.
  async function collect(key, d, liid, ct0, resumeCodes) {
    const counts = [ct0];
    let codes = resumeCodes ? resumeCodes.slice() : [];
    let relaunches = 0;
    for (let attemptNo = 0; attemptNo < 12; attemptNo++) {
      const ct = counts[Math.min(attemptNo, counts.length - 1)];
      S.status = 'launching ' + key;
      const fr = launch(d, liid, ct);
      const r = await ready(fr);
      if (W.closed) { S.status = 'REVIEW WINDOW CLOSED: reopen it'; return { codes, ok: false }; }
      if (r.startsWith('count:')) {
        const [A, B] = r.slice(6).split(',').map(Number);
        note(`${key}: bank wants count ${A} (got ${B})`);
        fr.remove();
        counts.push(A, B);
        continue;
      }
      if (r === 'signedout') {
        fr.remove();
        S.signedOut = true; S.status = 'SIGNED OUT: sign in to the bank in another tab, then it carries on by itself';
        note('signed out, waiting for sign-in');
        let back = false;
        while (!back) {
          await sleep(8000);
          const probe = launch(d, liid, ct);
          const pr = await ready(probe);
          probe.remove();
          if (pr === 'ok' || pr.startsWith('count:')) back = true;
        }
        S.signedOut = false; note('signed back in');
        attemptNo--; continue;
      }
      if (r === 'timeout') { note(key + ': launch timeout, retrying'); fr.remove(); await sleep(5000); continue; }
      // r === 'ok': fast-forward if resuming, then collect
      S.total = counter(fr)[1];
      const have = [];
      let idx = 0;
      let stuckSince = Date.now(), lastCode = null, pressHow = 0, lastPress = 0;
      S.status = 'running ' + key;
      let finished = false, failed = false;
      while (!finished && !failed) {
        const c = code(fr), cn = counter(fr);
        if (!readable(fr)) { failed = true; break; }
        if (c && c !== lastCode) {
          lastCode = c; stuckSince = Date.now();
          if (idx < codes.length) { // fast-forwarding through already-collected items
            if (codes[idx] !== c) note(`${key}: order differs at ${idx + 1}`);
            idx++;
          } else {
            codes.push(c); idx++; S.n = codes.length; S.sessionItems++;
            if (codes.length % 5 === 0) save(key, false, codes);
          }
          if (cn && cn[0] === cn[1]) { finished = true; break; } // last item: never press Exit
          pressHow = 0; lastPress = 0;
        }
        if (cn && c && cn[0] === cn[1] && c === lastCode && idx >= codes.length) { finished = true; break; }
        const now = Date.now();
        if (c && now - lastPress > (idx <= codes.length - 1 ? 1500 : 4000)) { press(fr, pressHow % 2); pressHow++; lastPress = now; }
        if (now - stuckSince > 90000) { failed = true; break; }
        await sleep(idx < codes.length ? 150 : 400);
      }
      fr.remove();
      if (finished) return { codes, ok: true };
      relaunches++;
      note(`${key}: stalled at ${codes.length}, relaunching (${relaunches})`);
      if (relaunches > 6) return { codes, ok: false };
    }
    return { codes, ok: false };
  }

  (async () => {
    // already-finished batches count as done
    for (const [key, , , , ct] of BATCHES) { const s = load(key); if (s && s.done) S.done += s.codes.length; }
    for (const [key, letter, d, liid, ct] of BATCHES) {
      const s = load(key);
      if (s && s.done) { note(`${key}: already done (${s.codes.length})`); continue; }
      S.batch = key; S.n = 0; S.total = ct;
      const res = await collect(key, d, liid, ct, s && s.codes && s.codes.length ? s.codes : null);
      save(key, res.ok, res.codes);
      S.done += res.codes.length;
      note(`${key}: ${res.ok ? 'done' : 'INCOMPLETE'} ${res.codes.length}/${ct}`);
    }
    // results file
    const out = {};
    let total = 0;
    for (const [key, letter] of BATCHES) { const s = load(key); if (s) for (const c of s.codes) { out[c] = letter; total++; } }
    localStorage.setItem('diff_RESULT', JSON.stringify(out));
    const blob = new Blob([JSON.stringify({ made: new Date().toISOString(), batches: BATCHES.map((b) => [b[0], (load(b[0]) || {}).done, ((load(b[0]) || {}).codes || []).length]), difficulty: out })], { type: 'application/json' });
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'oqb_difficulty_raw.json';
    document.body.appendChild(a); a.click(); a.remove();
    S.status = 'ALL DONE: oqb_difficulty_raw.json is in your Downloads (' + total + ' codes)';
    S.alive = false; note('finished');
    render();
  })().catch((e) => { S.status = 'ERROR ' + String(e).slice(0, 80); note('runner error ' + e); });
})();
