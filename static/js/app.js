// Vanilla JS: mobile menu, confirm dialog, loading buttons, dismissible notices.
(function () {
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Confirm dialog for destructive actions (forms with data-confirm).
  var dialog = document.getElementById("confirm-dialog");
  var pending = null;

  var passwordField = document.getElementById("confirm-password-field");
  var passwordInput = document.getElementById("confirm-password");
  var passwordError = document.getElementById("confirm-password-error");

  function closeDialog() {
    if (dialog && dialog.open) dialog.close();
    if (passwordInput) passwordInput.value = "";
    if (passwordError) passwordError.hidden = true;
    pending = null;
  }

  if (dialog) {
    dialog.addEventListener("click", function (event) {
      var action = event.target.getAttribute("data-dialog");
      if (action === "cancel" || event.target === dialog) { closeDialog(); }
      if (action === "ok" && pending) {
        var form = pending.form, submitter = pending.submitter;
        if (form.hasAttribute("data-password-confirm") && !passwordInput.value) {
          passwordError.hidden = false;
          passwordInput.focus();
          return;
        }
        if (form.hasAttribute("data-password-confirm")) {
          var hiddenPassword = form.querySelector('input[name="password_confirmation"]');
          if (!hiddenPassword) {
            hiddenPassword = document.createElement("input");
            hiddenPassword.type = "hidden";
            hiddenPassword.name = "password_confirmation";
            form.appendChild(hiddenPassword);
          }
          hiddenPassword.value = passwordInput.value;
        }
        form.dataset.confirmed = "1";
        closeDialog();
        form.requestSubmit(submitter || undefined);
      }
    });
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    var message = form.getAttribute("data-confirm");
    var needsPassword = form.hasAttribute("data-password-confirm");
    if ((message || needsPassword) && form.dataset.confirmed !== "1") {
      event.preventDefault();
      if (dialog && typeof dialog.showModal === "function") {
        document.getElementById("confirm-title").textContent = form.getAttribute("data-confirm-title") || "Please confirm";
        document.getElementById("confirm-message").textContent = message || "Confirm this action.";
        passwordField.hidden = !needsPassword;
        if (passwordInput) passwordInput.value = "";
        if (passwordError) passwordError.hidden = true;
        pending = { form: form, submitter: event.submitter };
        dialog.showModal();
        if (needsPassword) passwordInput.focus();
        else dialog.querySelector('[data-dialog="cancel"]').focus();
      } else if (!needsPassword && window.confirm(message)) {
        form.dataset.confirmed = "1";
        form.requestSubmit(event.submitter || undefined);
      }
      return;
    }
    // Loading state: show progress and block double submits.
    var button = event.submitter || form.querySelector('button[type="submit"]');
    if (button) {
      button.classList.add("is-loading");
      button.setAttribute("aria-busy", "true");
      setTimeout(function () { button.disabled = true; }, 0);
    }
  });

  // Restore buttons if the page is shown again from the back/forward cache.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    document.querySelectorAll(".btn.is-loading").forEach(function (b) {
      b.classList.remove("is-loading"); b.removeAttribute("aria-busy"); b.disabled = false;
    });
    document.querySelectorAll("form[data-confirmed]").forEach(function (f) { delete f.dataset.confirmed; });
  });

  // Notices: dismiss on click, success messages leave on their own.
  function dismiss(notice) {
    notice.classList.add("is-leaving");
    setTimeout(function () { notice.remove(); }, 250);
  }
  document.querySelectorAll(".notice").forEach(function (notice) {
    var close = notice.querySelector(".notice-close");
    if (close) close.addEventListener("click", function () { dismiss(notice); });
    if (notice.classList.contains("notice-success")) setTimeout(function () { dismiss(notice); }, 6000);
  });

  // One-time code page: six boxes, paste support, auto-submit, expiry and resend countdowns.
  var otp = document.querySelector("[data-otp]");
  if (otp) {
    var real = otp.querySelector("#id_code");
    var wrap = otp.querySelector(".otp-boxes");
    var timer = otp.querySelector("[data-timer]");
    var countdown = otp.querySelector("[data-countdown]");
    var confirmButton = otp.querySelector("[data-confirm-button]");
    var resend = otp.querySelector("[data-resend]");
    var note = otp.querySelector("[data-resend-note]");
    var expires = parseInt(otp.getAttribute("data-expires-in"), 10) || 0;
    var wait = parseInt(otp.getAttribute("data-resend-in"), 10) || 0;
    var boxes = [];

    function collect() { return boxes.map(function (b) { return b.value; }).join(""); }
    function sync() {
      real.value = collect();
      if (real.value.length === 6 && !confirmButton.disabled) { real.form.requestSubmit(); }
    }
    function fill(start, digits) {
      for (var i = 0; i < digits.length && start + i < boxes.length; i++) { boxes[start + i].value = digits[i]; }
      var next = Math.min(start + digits.length, boxes.length - 1);
      boxes[next].focus();
      sync();
    }
    if (wrap && real) {
      for (var n = 0; n < 6; n++) {
        var box = document.createElement("input");
        box.type = "text"; box.inputMode = "numeric"; box.maxLength = 1; box.placeholder = " ";
        box.className = "otp-box"; box.setAttribute("aria-label", "Digit " + (n + 1)); box.autocomplete = "off";
        box.disabled = real.disabled;
        wrap.appendChild(box); boxes.push(box);
      }
      boxes.forEach(function (box, index) {
        box.addEventListener("input", function () {
          var digits = box.value.replace(/\D/g, "");
          box.value = "";
          if (digits) { fill(index, digits); }
        });
        box.addEventListener("keydown", function (event) {
          if (event.key === "Backspace" && !box.value && index > 0) { boxes[index - 1].value = ""; boxes[index - 1].focus(); sync(); }
          if (event.key === "ArrowLeft" && index > 0) { boxes[index - 1].focus(); }
          if (event.key === "ArrowRight" && index < 5) { boxes[index + 1].focus(); }
        });
        box.addEventListener("paste", function (event) {
          event.preventDefault();
          var digits = (event.clipboardData.getData("text") || "").replace(/\D/g, "").slice(0, 6);
          if (digits) { fill(0, digits); }
        });
      });
      otp.classList.add("has-boxes");
      if (!real.disabled) { boxes[0].focus(); }
    }

    function format(total) { var m = Math.floor(total / 60), s = total % 60; return m + ":" + (s < 10 ? "0" : "") + s; }
    function tick() {
      if (countdown && expires > 0) { countdown.textContent = format(expires); }
      if (expires === 0 && countdown) {
        timer.classList.add("is-expired");
        timer.innerHTML = "<strong>This code has expired.</strong> Send yourself a new one below.";
        confirmButton.disabled = true;
        boxes.forEach(function (b) { b.disabled = true; });
      }
      if (resend) {
        if (wait > 0) { resend.disabled = true; if (note) note.textContent = "Available in " + wait + "s"; }
        else { resend.disabled = false; if (note) note.textContent = ""; }
      }
    }
    tick();
    var interval = setInterval(function () {
      if (expires > 0) { expires -= 1; }
      if (wait > 0) { wait -= 1; }
      tick();
      if (expires === 0 && wait === 0) { clearInterval(interval); }
    }, 1000);
  }

  // Date pickers open on today and cannot pick a past date.
  var now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  var min = now.toISOString().slice(0, 16);
  document.querySelectorAll('input[type="datetime-local"]').forEach(function (input) { input.min = min; });
})();
