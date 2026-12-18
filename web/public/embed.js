/* BharatAgent Studio website widget (Task 1, R1).
   Usage, before </body> on any page:
     <script src="https://<your-studio>/embed.js" data-agent="<share link id>" async></script>
   It adds a round chat button in the bottom-right corner; clicking it opens the shared agent in a panel (an iframe
   of the studio's public share page). Nothing else on the host page is read or changed. */
(function () {
  var script = document.currentScript;
  if (!script || !script.getAttribute("data-agent")) return;
  var slug = script.getAttribute("data-agent");
  var origin = new URL(script.src, window.location.href).origin;
  var label = script.getAttribute("data-label") || "Ask us";
  var open = false;

  var button = document.createElement("button");
  button.type = "button";
  button.setAttribute("aria-label", label);
  button.setAttribute("aria-expanded", "false");
  button.textContent = "💬";
  button.style.cssText = "position:fixed;right:20px;bottom:20px;width:56px;height:56px;border-radius:50%;border:0;" +
    "background:#6a3df0;color:#fff;font-size:24px;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.25);z-index:2147483646;";

  var frame = document.createElement("iframe");
  frame.title = "Chat assistant";
  frame.src = origin + "/#/share/" + encodeURIComponent(slug) + "?embed=1";
  frame.loading = "lazy";
  frame.style.cssText = "position:fixed;right:20px;bottom:88px;width:min(380px,calc(100vw - 40px));" +
    "height:min(560px,calc(100vh - 120px));border:1px solid #ddd;border-radius:14px;background:#fff;" +
    "box-shadow:0 10px 30px rgba(0,0,0,.25);z-index:2147483647;display:none;";

  button.addEventListener("click", function () {
    open = !open;
    frame.style.display = open ? "block" : "none";
    button.setAttribute("aria-expanded", String(open));
    button.textContent = open ? "✕" : "💬";
  });

  function mount() { document.body.appendChild(frame); document.body.appendChild(button); }
  if (document.body) mount(); else document.addEventListener("DOMContentLoaded", mount);
})();
