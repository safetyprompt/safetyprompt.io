/* 새 버전 알림: GitHub에 파일을 새로 올리면 version.json 이 바뀌고, 앱이 '업데이트' 여부를 물어봅니다. */
(function () {
  const KEY = "spVer", SKIP = "spVerSkip";
  const get = k => { try { return localStorage.getItem(k) } catch (e) { return null } };
  const set = (k, v) => { try { localStorage.setItem(k, v) } catch (e) {} };
  const sget = k => { try { return sessionStorage.getItem(k) } catch (e) { return null } };
  const sset = (k, v) => { try { sessionStorage.setItem(k, v) } catch (e) {} };
  let open = false;

  if ("serviceWorker" in navigator) {
    try { navigator.serviceWorker.register("sw.js").catch(() => {}) } catch (e) {}
  }

  function css() {
    if (document.getElementById("upCss")) return;
    const s = document.createElement("style"); s.id = "upCss";
    s.textContent = `.upbg{position:fixed;inset:0;z-index:999;background:rgba(10,12,15,.55);display:flex;align-items:center;justify-content:center;padding:20px}
.upbox{background:#fff;color:#151515;border-radius:16px;max-width:360px;width:100%;padding:24px 22px 18px;box-shadow:0 20px 60px rgba(0,0,0,.35);font:16px/1.7 "IBM Plex Sans KR",system-ui,sans-serif}
.upbox b{display:block;font-size:19px;margin-bottom:4px}
.upbox p{margin:0 0 18px;color:#5d5d5d;font-size:14px}
.upbtn{display:flex;gap:10px}.upbtn button{flex:1;min-height:48px;border-radius:10px;font:700 16px/1 "IBM Plex Sans KR",sans-serif;cursor:pointer;border:1px solid #d5d7db;background:#fff;color:#151515}
.upbtn .y{background:#3D7BFF;border-color:#3D7BFF;color:#fff}`;
    document.head.appendChild(s);
  }

  function apply(v) {
    set(KEY, v);
    const done = () => location.reload();
    const sw = navigator.serviceWorker && navigator.serviceWorker.controller;
    if (!sw) { done(); return; }
    let t = setTimeout(done, 6000);
    navigator.serviceWorker.addEventListener("message", e => { if (e.data === "refreshed") { clearTimeout(t); done(); } });
    sw.postMessage("refresh");
  }

  function ask(v, info) {
    if (open) return; open = true; css();
    const bg = document.createElement("div"); bg.className = "upbg"; bg.setAttribute("role", "dialog"); bg.setAttribute("aria-modal", "true");
    bg.innerHTML = `<div class="upbox"><b>업데이트가 있습니다.</b>업데이트 하시겠습니까?<p>${info ? "새 버전: " + info : ""}</p><div class="upbtn"><button type="button" class="n">아니오</button><button type="button" class="y">예</button></div></div>`;
    document.body.appendChild(bg);
    bg.querySelector(".y").onclick = () => { bg.querySelector(".y").textContent = "적용 중…"; apply(v); };
    bg.querySelector(".n").onclick = () => { sset(SKIP, v); bg.remove(); open = false; };
    bg.querySelector(".y").focus();
  }

  async function check() {
    try {
      const r = await fetch("version.json?t=" + Date.now(), { cache: "no-store" });
      if (!r.ok) return;
      const j = await r.json(); const v = j && j.version; if (!v) return;
      const cur = get(KEY);
      if (!cur) { set(KEY, v); return; }            // 처음 설치: 현재 버전으로 기록
      if (cur === v || sget(SKIP) === v) return;
      ask(v, j.built || "");
    } catch (e) {}
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", check); else check();
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") check(); });
})();
