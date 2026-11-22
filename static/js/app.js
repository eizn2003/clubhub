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

  function closeDialog() { if (dialog && dialog.open) dialog.close(); pending = null; }

  if (dialog) {
    dialog.addEventListener("click", function (event) {
      var action = event.target.getAttribute("data-dialog");
      if (action === "cancel" || event.target === dialog) { closeDialog(); }
      if (action === "ok" && pending) {
        var form = pending.form, submitter = pending.submitter;
        form.dataset.confirmed = "1";
        closeDialog();
        form.requestSubmit(submitter || undefined);
      }
    });
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    var message = form.getAttribute("data-confirm");
    if (message && form.dataset.confirmed !== "1") {
      event.preventDefault();
      if (dialog && typeof dialog.showModal === "function") {
        document.getElementById("confirm-title").textContent = form.getAttribute("data-confirm-title") || "Please confirm";
        document.getElementById("confirm-message").textContent = message;
        pending = { form: form, submitter: event.submitter };
        dialog.showModal();
        dialog.querySelector('[data-dialog="cancel"]').focus();
      } else if (window.confirm(message)) {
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

  // Date pickers open on today and cannot pick a past date.
  var now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  var min = now.toISOString().slice(0, 16);
  document.querySelectorAll('input[type="datetime-local"]').forEach(function (input) { input.min = min; });
})();
