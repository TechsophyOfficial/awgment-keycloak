/* Awgment login behaviour. Replaces the inline onclick/onchange/onsubmit handlers of keycloak.v2
   so the theme works under a strict Content-Security-Policy (no inline event handlers). */
(function () {
  "use strict";
  var CALLS = { printRecoveryCodes: 1, downloadRecoveryCodes: 1, copyRecoveryCodes: 1, refreshPage: 1 };

  document.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target.closest("[data-awgment-href],[data-awgment-submit-form],[data-awgment-submit-form-id],[data-awgment-otp-id],[data-awgment-call]") : null;
    if (!t) return;
    if (t.hasAttribute("data-awgment-href")) { window.location.href = t.getAttribute("data-awgment-href"); return; }
    if (t.hasAttribute("data-awgment-submit-form-id")) {
      e.preventDefault();
      var f2 = document.getElementById(t.getAttribute("data-awgment-submit-form-id"));
      if (f2) f2.submit();
      return;
    }
    if (t.hasAttribute("data-awgment-submit-form")) {
      var form = document.forms[parseInt(t.getAttribute("data-awgment-submit-form"), 10)];
      if (form) form.submit();
      return;
    }
    if (t.hasAttribute("data-awgment-otp-id") && typeof window.toggleOTP === "function") {
      window.toggleOTP(parseInt(t.getAttribute("data-awgment-otp-index"), 10), t.getAttribute("data-awgment-otp-id"));
      return;
    }
    var fn = t.getAttribute("data-awgment-call");
    if (fn && CALLS[fn] && typeof window[fn] === "function") window[fn]();
  });

  document.addEventListener("change", function (e) {
    var t = e.target;
    if (t.hasAttribute && t.hasAttribute("data-awgment-nav")) {
      if (t.value) window.location.href = t.value;
    } else if (t.hasAttribute && t.hasAttribute("data-awgment-enable-target")) {
      var target = document.getElementById(t.getAttribute("data-awgment-enable-target"));
      if (target) target.disabled = !t.checked;
    }
  });

  document.addEventListener("submit", function (e) {
    var f = e.target;
    if (f.hasAttribute && f.hasAttribute("data-awgment-disable-on-submit")) {
      var b = f.elements["login"];
      if (b) setTimeout(function () { b.disabled = true; }, 0);   /* prevent double submit */
    }
  }, true);
})();
