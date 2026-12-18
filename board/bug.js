// dev-flow へのバグ報告: 右上の虫のボタン → 文と画像(貼り付け・ドロップ・選ぶ)を送る。
// 送ったものは ~/.agent/devflow/bugs/ に残り、dev-flow の hub へ届く(hub が issue を立てる)。
(function () {
  "use strict";
  var MAX_IMAGES = 6, MAX_BYTES = 8 * 1024 * 1024, POLL_MS = 30000;

  var css = [
    "#bug-open { display: inline-flex; align-items: center; gap: 4px; min-height: 28px; padding: 0 6px; border: none; border-radius: 6px; background: none; color: var(--sub); cursor: pointer; }",
    "#bug-open:hover { background: var(--hover); color: var(--text); }",
    "#bug-open:focus-visible, #bug-dlg :focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }",
    "#bug-open .n { font-size: var(--fs-s); color: var(--accent); font-variant-numeric: tabular-nums; }",
    "#bug-dlg { margin: auto; width: min(560px, calc(100vw - 32px)); max-height: calc(100dvh - 48px); padding: 0; background: var(--panel); color: var(--text); border: 1px solid var(--line); border-radius: 10px; }",
    "#bug-dlg::backdrop { background: var(--scrim); }",
    "#bug-dlg form { display: flex; flex-direction: column; gap: 12px; padding: 16px; }",
    "#bug-dlg h2 { font-size: var(--fs-l); font-weight: 600; }",
    "#bug-dlg .hint { font-size: var(--fs-s); color: var(--mute); }",
    "#bug-dlg textarea { width: 100%; min-height: 120px; resize: vertical; background: var(--input); color: var(--text); border: 1px solid var(--field-line); border-radius: 6px; padding: 8px; font: inherit; }",
    "#bug-drop { border: 1px dashed var(--field-line); border-radius: 6px; padding: 10px; font-size: var(--fs-s); color: var(--sub); display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }",
    "#bug-drop.over { border-color: var(--accent); background: var(--sel-bg); }",
    "#bug-drop .thumb { position: relative; width: 72px; height: 54px; border-radius: 4px; overflow: hidden; border: 1px solid var(--line); }",
    "#bug-drop .thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }",
    "#bug-drop .thumb button { position: absolute; top: 2px; right: 2px; width: 20px; height: 20px; border-radius: 10px; border: none; background: var(--scrim); color: var(--text); cursor: pointer; line-height: 1; }",
    "#bug-dlg .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }",
    "#bug-dlg .why { font-size: var(--fs-s); color: var(--sub); }",
    "#bug-dlg .why.err { color: var(--err); }",
    "#bug-list { list-style: none; padding: 0; display: flex; flex-direction: column; gap: 6px; max-height: 220px; overflow: auto; border-top: 1px solid var(--line); padding-top: 10px; }",
    "#bug-list li { font-size: var(--fs-s); display: grid; grid-template-columns: auto 1fr auto; gap: 8px; align-items: baseline; }",
    "#bug-list .when { color: var(--mute); font-variant-numeric: tabular-nums; }",
    "#bug-list .txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }",
    "#bug-list .st { color: var(--sub); white-space: nowrap; }",
    "#bug-list .st.done { color: var(--done); }",
    "#bug-list a { color: var(--accent); }"
  ].join("\n");

  var ICON = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">' +
    '<path d="M9 7a3 3 0 0 1 6 0"/><rect x="7" y="7" width="10" height="12" rx="5"/><path d="M12 11v8M3 13h4M17 13h4M4 7l3 2M20 7l-3 2M4 19l3-2M20 19l-3-2"/></svg>';

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  var style = el("style"); style.textContent = css; document.head.appendChild(style);

  var open = el("button"); open.type = "button"; open.id = "bug-open";
  open.title = "dev-flow のバグを報告する(dev-flow の hub に届き、issue になる)";
  open.setAttribute("aria-label", "dev-flow のバグを報告する");
  open.innerHTML = ICON;
  var count = el("span", "n"); count.hidden = true; open.appendChild(count);
  (document.getElementById("bug-slot") || document.body).appendChild(open);

  var dlg = el("dialog"); dlg.id = "bug-dlg"; dlg.setAttribute("aria-labelledby", "bug-title");
  dlg.innerHTML =
    '<form method="dialog" novalidate>' +
    '<h2 id="bug-title">dev-flow へのバグ報告</h2>' +
    '<p class="hint">dev-flow の hub(dev-flow-board-hub)に届き、hub が issue を立てる。hub が止まっていても、起きたときに届く。</p>' +
    '<textarea id="bug-text" maxlength="4000" required placeholder="何が起きたか・どうすると起きるか・どうなってほしいか"></textarea>' +
    '<div id="bug-drop" tabindex="0" aria-label="画像: 貼り付け(Ctrl+V)・ドロップ・選ぶ">' +
    '<span id="bug-drop-hint">画像: ここに貼り付け(Ctrl+V)かドロップ、または</span>' +
    '<button type="button" class="btn small" id="bug-pick">選ぶ</button>' +
    '<input type="file" id="bug-file" accept="image/png,image/jpeg,image/gif,image/webp" multiple hidden></div>' +
    '<label class="row hint"><input type="checkbox" id="bug-tab" checked> <span id="bug-tab-label"></span></label>' +
    '<div class="row"><button type="button" class="btn primary" id="bug-send">送る</button>' +
    '<button type="button" class="btn" id="bug-close">閉じる</button>' +
    '<span class="why" id="bug-why" aria-live="polite"></span></div>' +
    '<ul id="bug-list" aria-label="これまでの報告"></ul>' +
    '</form>';
  document.body.appendChild(dlg);

  var $ = function (id) { return document.getElementById(id); };
  var text = $("bug-text"), drop = $("bug-drop"), file = $("bug-file"), why = $("bug-why"), send = $("bug-send");
  var images = [];  // {data: dataURL}

  function say(msg, err) { why.textContent = msg; why.classList.toggle("err", !!err); }

  function currentProject() {
    var b = document.querySelector('#tabs [role="tab"][aria-selected="true"]');
    return b && b.dataset.project ? b.dataset.project : "";
  }

  function renderThumbs() {
    Array.prototype.slice.call(drop.querySelectorAll(".thumb")).forEach(function (t) { t.remove(); });
    images.forEach(function (img, i) {
      var t = el("span", "thumb"), pic = el("img"), x = el("button", "", "×");
      pic.src = img.data; pic.alt = "添付 " + (i + 1);
      x.type = "button"; x.setAttribute("aria-label", "添付 " + (i + 1) + " を外す");
      x.addEventListener("click", function () { images.splice(i, 1); renderThumbs(); });
      t.appendChild(pic); t.appendChild(x);
      drop.insertBefore(t, $("bug-drop-hint"));
    });
    $("bug-drop-hint").textContent = images.length ? "画像 " + images.length + " 枚。足すなら貼り付け・ドロップ、または" :
      "画像: ここに貼り付け(Ctrl+V)かドロップ、または";
  }

  var reading = 0;  // 読み込み中の枚数(枚数の上限は、読み終わる前の分も数える)
  function addFiles(list) {
    Array.prototype.slice.call(list || []).forEach(function (f) {
      if (!/^image\/(png|jpeg|gif|webp)$/.test(f.type)) { say("画像は png・jpg・gif・webp だけ: " + f.name, true); return; }
      if (f.size > MAX_BYTES) { say("画像が大きすぎる(1 枚 8 MB まで): " + f.name, true); return; }
      if (images.length + reading >= MAX_IMAGES) { say("画像は " + MAX_IMAGES + " 枚まで", true); return; }
      var r = new FileReader();
      reading++;
      r.onerror = function () { reading--; say("画像を読めなかった: " + f.name, true); };
      r.onload = function () {
        reading--;
        images.push({ data: String(r.result) }); renderThumbs();
      };
      r.readAsDataURL(f);
    });
  }

  function fmt(at) {
    var d = new Date(at * 1000), p = function (n) { return String(n).padStart(2, "0"); };
    return p(d.getMonth() + 1) + "/" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }

  function statusOf(b) {
    if (b.done) return { text: "対応済み", cls: "done" };
    if (b.issue) return { text: "issue", link: b.issue };
    return { text: b.delivery === "delivered" ? "hub に届けた" : "配達待ち" };
  }

  function renderList(doc) {
    var ul = $("bug-list"); ul.textContent = "";
    (doc.bugs || []).forEach(function (b) {
      var li = el("li"), st = statusOf(b), s = el("span", "st " + (st.cls || ""));
      var src = b.source && b.source.via === "flow" ? (b.source.project || "") + " の hub から: " : "";
      li.appendChild(el("span", "when", fmt(b.at)));
      var t = el("span", "txt", src + b.text + (b.images ? "(画像 " + b.images + ")" : "")); t.title = b.text;
      li.appendChild(t);
      if (st.link) {
        var a = el("a", "", (st.link.match(/\/(\d+)$/) ? "issue #" + st.link.match(/\/(\d+)$/)[1] : "issue"));
        a.href = st.link; a.target = "_blank"; a.rel = "noopener"; s.appendChild(a);
      } else { s.textContent = st.text; }
      li.appendChild(s); ul.appendChild(li);
    });
    if (!(doc.bugs || []).length) ul.appendChild(el("li", "hint", "まだ報告は無い"));
    count.hidden = !doc.open; count.textContent = doc.open ? String(doc.open) : "";
    open.title = "dev-flow のバグを報告する" + (doc.open ? "(未対応 " + doc.open + " 件)" : "");
  }

  function refresh() {
    return fetch("api/bugs", { cache: "no-store" }).then(function (r) { return r.json(); })
      .then(function (doc) { if (doc && doc.ok) renderList(doc); }).catch(function () {});
  }

  open.addEventListener("click", function () {
    var p = currentProject();
    $("bug-tab-label").textContent = p ? "いま開いているタブ(" + p + ")のこととして送る" : "どのタブのことかは付けない";
    $("bug-tab").disabled = !p; $("bug-tab").checked = !!p;
    say(""); refresh(); dlg.showModal(); text.focus();
  });
  $("bug-close").addEventListener("click", function () { dlg.close(); });
  $("bug-pick").addEventListener("click", function () { file.click(); });
  file.addEventListener("change", function () { addFiles(file.files); file.value = ""; });
  dlg.addEventListener("paste", function (e) {
    var files = Array.prototype.slice.call((e.clipboardData && e.clipboardData.files) || []);
    if (files.length) { e.preventDefault(); addFiles(files); }
  });
  ["dragenter", "dragover"].forEach(function (k) {
    drop.addEventListener(k, function (e) { e.preventDefault(); drop.classList.add("over"); });
  });
  ["dragleave", "drop"].forEach(function (k) {
    drop.addEventListener(k, function (e) { e.preventDefault(); drop.classList.remove("over"); });
  });
  drop.addEventListener("drop", function (e) { addFiles(e.dataTransfer && e.dataTransfer.files); });

  send.addEventListener("click", function () {
    var body = text.value.trim();
    if (!body) { say("何が起きたかを書いてください", true); text.focus(); return; }
    var p = $("bug-tab").checked ? currentProject() : "";
    send.disabled = true; say("送っている…");
    fetch("api/bug", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: body, project: p || null, images: images.map(function (i) { return i.data; }) })
    }).then(function (r) { return r.json().then(function (doc) { return { ok: r.ok, doc: doc }; }); })
      .then(function (res) {
        if (!res.ok || !res.doc.ok) { say("送れなかった: " + ((res.doc && res.doc.error) || "不明"), true); return; }
        text.value = ""; images = []; renderThumbs();
        say("残した(" + res.doc.id + ")。dev-flow の hub へ届ける");
        refresh();
      })
      .catch(function () { say("送れなかった: board に届かない", true); })
      .then(function () { send.disabled = false; });
  });

  refresh();
  setInterval(refresh, POLL_MS);
})();
