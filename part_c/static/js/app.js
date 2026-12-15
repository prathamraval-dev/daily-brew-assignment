"use strict";

(function () {
  function setStatus(el, text) {
    if (el) {
      el.textContent = text;
    }
  }

  function updateDraftBadge(textarea) {
    const replyBox = textarea.closest(".reply-box");
    if (!replyBox) {
      return;
    }
    const badge = replyBox.querySelector("[data-draft-status]");
    if (!badge) {
      return;
    }
    const modified = textarea.value !== textarea.defaultValue;
    badge.textContent = modified
      ? "Edited Draft — Ready to Copy"
      : "Draft — Ready to Copy";
  }

  async function copyTextareaValue(textarea) {
    const text = textarea.value;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (_err) {
        // Fall through to legacy selection fallback when Clipboard API is restricted.
      }
    }

    textarea.focus();
    textarea.select();
    try {
      return document.execCommand("copy");
    } catch (_err) {
      return false;
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".reply-textarea").forEach(function (textarea) {
      textarea.addEventListener("input", function () {
        updateDraftBadge(textarea);
      });
    });

    document.querySelectorAll(".copy-reply-btn").forEach(function (button) {
      button.addEventListener("click", async function () {
        const targetId = button.getAttribute("data-target");
        const textarea = targetId ? document.getElementById(targetId) : null;
        const replyBox = button.closest(".reply-box");
        const feedback = replyBox ? replyBox.querySelector(".copy-feedback") : null;
        if (!textarea) {
          setStatus(feedback, "Unable to locate draft.");
          return;
        }
        const ok = await copyTextareaValue(textarea);
        setStatus(
          feedback,
          ok ? "Copied draft to clipboard." : "Copy failed — select text manually."
        );
      });
    });

    document.querySelectorAll(".reset-reply-btn").forEach(function (button) {
      button.addEventListener("click", function () {
        const targetId = button.getAttribute("data-target");
        const textarea = targetId ? document.getElementById(targetId) : null;
        const replyBox = button.closest(".reply-box");
        const feedback = replyBox ? replyBox.querySelector(".copy-feedback") : null;
        if (!textarea) {
          return;
        }
        textarea.value = textarea.defaultValue;
        updateDraftBadge(textarea);
        setStatus(feedback, "Restored suggested draft.");
      });
    });
  });
})();
