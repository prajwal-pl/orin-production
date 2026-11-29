(function () {
  "use strict";

  var config = window.ORIN_SITE_CONFIG || {};
  var downloads = config.downloads || {};
  var releasesUrl = config.releasesUrl || "https://github.com/prajwal-pl/orin-production/releases";

  function detectOS() {
    var ua = navigator.userAgent || "";
    var platform =
      (navigator.userAgentData && navigator.userAgentData.platform) ||
      navigator.platform ||
      "";

    // iPadOS can report a desktop macOS platform. Touch points distinguish it.
    if (/android/i.test(ua)) {
      return "android";
    }
    if (/iphone|ipad|ipod/i.test(ua)) {
      return "ios";
    }
    if (/mac/i.test(platform) && navigator.maxTouchPoints > 1) {
      return "ios";
    }
    if (/mac/i.test(platform) || /Mac OS X/i.test(ua)) {
      return "macos";
    }
    if (/win/i.test(platform) || /Windows/i.test(ua)) {
      return "windows";
    }
    if (/linux/i.test(platform) || /Linux/i.test(ua)) {
      return "linux";
    }
    return "unknown";
  }

  function detectLabel(os) {
    if (os === "linux") {
      return "Linux detected · x86_64 .deb package";
    }
    if (os === "macos") {
      return "macOS detected · Apple silicon .dmg preview";
    }
    if (os === "windows") {
      return "Windows detected · x64 installer";
    }
    if (os === "ios" || os === "android") {
      return "You are on mobile · Orin runs on desktop; Telegram works anywhere";
    }
    return "Choose the build for your desktop · Linux, macOS, or Windows";
  }

  function setEmailLinks() {
    document.querySelectorAll("[data-email]").forEach(function (el) {
      var key = el.getAttribute("data-email");
      var email = config[key + "Email"];
      if (!email) {
        return;
      }
      el.textContent = email;
      if (el.tagName === "A") {
        el.setAttribute("href", "mailto:" + email);
      }
    });
  }

  function setVersion() {
    if (!config.version) {
      return;
    }
    document.querySelectorAll("[data-version]").forEach(function (el) {
      el.textContent = config.version;
    });
  }

  function setCanonical() {
    if (!config.siteUrl) {
      return;
    }
    var path = (window.location.pathname || "/").replace(/\/index\.html$/, "/");
    var url = config.siteUrl.replace(/\/$/, "") + path;
    var canonical = document.querySelector('link[rel="canonical"]');
    var ogUrl = document.querySelector('meta[property="og:url"]');
    if (canonical) {
      canonical.setAttribute("href", url);
    }
    if (ogUrl) {
      ogUrl.setAttribute("content", url);
    }
  }

  function applyDownloads() {
    var os = detectOS();
    var info = downloads[os];
    var mobile = os === "ios" || os === "android";
    var label = detectLabel(os);

    document.documentElement.setAttribute("data-os", os);

    document.querySelectorAll("[data-detected-os]").forEach(function (el) {
      el.textContent = label;
    });

    document.querySelectorAll("[data-download-link]").forEach(function (link) {
      if (info) {
        link.setAttribute("href", info.url);
        link.setAttribute("aria-label", "Download Orin for " + info.name);
        link.setAttribute("download", info.filename);
        if (link.hasAttribute("data-primary-cta")) {
          link.textContent = "Download for " + info.name;
        }
        return;
      }

      link.setAttribute("href", "#download");
      link.setAttribute("aria-label", mobile ? "View desktop downloads" : "Choose a desktop download");
      if (link.hasAttribute("data-primary-cta")) {
        link.textContent = mobile ? "View desktop downloads" : "Choose your desktop";
      }
    });

    document.querySelectorAll("[data-os-card]").forEach(function (card) {
      var isMatch = card.getAttribute("data-os-card") === os;
      card.classList.toggle("is-detected", isMatch);
      var flag = card.querySelector("[data-os-flag]");
      if (flag) {
        flag.textContent = isMatch ? "Detected on this device" : "";
      }
    });

    document.querySelectorAll("[data-os-link]").forEach(function (link) {
      var key = link.getAttribute("data-os-link");
      var item = downloads[key];
      if (item) {
        link.setAttribute("href", item.url);
        link.setAttribute("download", item.filename);
        link.setAttribute("aria-label", "Download Orin for " + item.name);
      } else {
        link.setAttribute("href", releasesUrl);
      }
    });

    // Keep the release link honest if an OS-specific asset has not been published yet.
    var allReleases = document.querySelector("[data-all-releases]");
    if (allReleases) {
      allReleases.setAttribute("href", releasesUrl);
    }
  }

  function setYear() {
    document.querySelectorAll("[data-year]").forEach(function (el) {
      el.textContent = String(new Date().getFullYear());
    });
  }

  function init() {
    setEmailLinks();
    setVersion();
    setCanonical();
    setYear();
    applyDownloads();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
