/* Shared helpers for every page: API calls, BDT formatting, navigation. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** Call the backend service cleanly without technical jargon. */
async function api(path, options = {}) {
  if (window.__staticApi) return window.__staticApi(path, options);
  const t0 = performance.now();
  try {
    const res = await fetch((window.API_BASE || "") + path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, status: res.status, data, ms: Math.round(performance.now() - t0) };
  } catch (err) {
    return { 
      ok: false, 
      status: 0, 
      data: { error: "Service is temporarily unavailable. Please try again later." },
      ms: Math.round(performance.now() - t0) 
    };
  }
}

/** 12345678 -> "1,23,45,678" (South-Asian digit grouping). */
function groupBD(n) {
  if (n == null || isNaN(n)) return "—";
  const s = Math.round(Math.abs(n)).toString();
  const out = s.length <= 3 ? s : s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3);
  return (n < 0 ? "-" : "") + out;
}
const taka = (n) => (n == null ? "—" : "৳" + groupBD(n));
function inWords(n) {
  if (n == null || isNaN(n)) return "—";
  if (n >= 1e7) return (n / 1e7).toFixed(2) + " crore";
  if (n >= 1e5) return (n / 1e5).toFixed(1) + " lakh";
  return groupBD(n);
}
const escapeHtml = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "'" }[c]));
const pct = (x, d = 1) => (x * 100).toFixed(d) + "%";

/* navigation: highlight the current page, mobile menu */
(function nav() {
  const page = location.pathname.split("/").pop() || "index.html";
  $$(".nav a").forEach((a) => {
    if (a.getAttribute("href") === page) { a.classList.add("active"); a.setAttribute("aria-current", "page"); }
  });
  const btn = $(".menu-btn");
  if (btn) btn.addEventListener("click", () => {
    const open = $(".nav").classList.toggle("open");
    btn.setAttribute("aria-expanded", open);
  });
})();

/* Service status indicator */
(async function status() {
  const pill = $("#api-status");
  if (!pill) return;
  const r = await api("/health");
  if (r.ok) {
    pill.textContent = "Valuation Service Active";
  } else {
    pill.textContent = "Service Offline";
    pill.classList.add("down");
  }
})();
/* Language Switcher (English / Bangla) */
(function initLanguage() {
  const dict = {
    // Navigation & Header
    "Estimate Price": "দাম যাচাই করুন",
    "Properties": "ফ্ল্যাট সমূহ",
    "Post Ad": "বিজ্ঞাপন দিন",
    "Area Guide": "এলাকাভিত্তিক দাম",
    "About Us": "আমাদের সম্পর্কে",
    "Valuation Service Active": "সার্ভিস চালু আছে",
    "Service Offline": "সার্ভিস বন্ধ আছে",
    "Menu": "মেনু",

    // Home Page (index.html)
    "Instant Property Price Estimator": "মুহূর্তেই আপনার ফ্ল্যাটের সম্ভাব্য দাম জানুন",
    "Select your city and neighborhood, enter the apartment size and room details, then click Estimate Price.": "আপনার শহর ও এলাকা নির্বাচন করুন, ফ্ল্যাটের আয়তন ও রুমের তথ্য দিন এবং 'দাম যাচাই করুন' বাটনে ক্লিক করুন।",
    "City": "শহর",
    "Area / Neighborhood": "এলাকা / মহল্লা",
    "Apartment Size (sqft)": "ফ্ল্যাটের আয়তন (বর্গফুট)",
    "Bedrooms": "বেডরুম",
    "Bathrooms": "বাথরুম",
    "Your property valuation will appear here": "আপনার প্রোপার্টির সম্ভাব্য বাজারদর এখানে দেখাবে",
    "Fill out the property details on the left to get an instant market value estimate in BDT based on current neighborhood trends.": "বর্তমান বাজারদর অনুযায়ী আপনার ফ্ল্যাটের আনুমানিক মূল্য জানতে বামপাশের তথ্যগুলো পূরণ করুন।",
    "Recent Estimates": "সাম্প্রতিক হিসাবসমূহ",

    // Properties Page (properties.html)
    "Apartments for Sale": "বিক্রয়যোগ্য ফ্ল্যাট সমূহ",
    "Browse properties listed directly by owners and verified brokers.": "মালিক এবং ভেরিফাইড ব্রোকারদের দেওয়া ফ্ল্যাটের বিজ্ঞাপনগুলো দেখুন।",
    "+ Post Free Ad": "+ ফ্রি বিজ্ঞাপন দিন",
    "Search by Area": "এলাকা অনুযায়ী খুঁজুন",
    "Filter Properties": "ফ্ল্যাট খুঁজুন",
    "Loading properties…": "ফ্ল্যাটের তালিকা লোড হচ্ছে…",
    "No properties listed yet": "এখনো কোনো ফ্ল্যাটের বিজ্ঞাপন দেওয়া হয়নি",
    "Be the first to list an apartment for sale!": "প্রথম বিক্রেতা হিসেবে আপনার ফ্ল্যাটের বিজ্ঞাপন দিন!",
    "Post an Ad": "বিজ্ঞাপন দিন",
    "Contact Seller": "বিক্রেতার সাথে যোগাযোগ",

    // Post Property Page (post-property.html)
    "Sell Your Property": "আপনার ফ্ল্যাট বিক্রি করুন",
    "Owners and brokers can list apartments for sale. Reach genuine buyers across Bangladesh.": "মালিক এবং ব্রোকাররা সহজেই ফ্ল্যাটের বিজ্ঞাপন দিতে পারবেন এবং প্রকৃত ক্রেতাদের কাছে পৌঁছাতে পারবেন।",
    "Ad Title *": "বিজ্ঞাপনের শিরোনাম *",
    "City *": "শহর *",
    "Area / Neighborhood *": "এলাকা / মহল্লা *",
    "Size (sqft) *": "আয়তন (বর্গফুট) *",
    "Asking Price (BDT) *": "কাঙ্ক্ষিত দাম (টাকা) *",
    "Bedrooms *": "বেডরুম *",
    "Bathrooms *": "বাথরুম *",
    "Your Name *": "আপনার নাম *",
    "Phone / WhatsApp *": "ফোন / হোয়াটসঅ্যাপ নম্বর *",
    "Posted By *": "বিজ্ঞাপনদাতার পরিচয় *",
    "Property Owner": "ফ্ল্যাটের মালিক",
    "Real Estate Broker / Agent": "রিয়েল এস্টেট ব্রোকার / এজেন্ট",
    "Apartment Photo (Optional)": "ফ্ল্যাটের ছবি (ঐচ্ছিক)",
    "Additional Details (Optional)": "অতিরিক্ত বিবরণ (ঐচ্ছিক)",
    "Publish Property Ad": "বিজ্ঞাপন প্রকাশ করুন",
    "Smart Price Helper": "স্মার্ট প্রাইস হেল্পার",
    "Not sure what price to ask? Enter your City, Area, Size, Bedrooms, and Bathrooms on the left, then click below to check the estimated market price.": "কত দাম চাইবেন বুঝতে পারছেন না? বামপাশে শহর, এলাকা, আয়তন ও রুমের সংখ্যা দিয়ে নিচের বাটনে ক্লিক করে বর্তমান বাজারদর জেনে নিন।",
    "Check Estimated Market Value": "সম্ভাব্য বাজারদর যাচাই করুন",

    // Area Guide (areas.html)
    "Neighborhood Price Guide": "এলাকাভিত্তিক ফ্ল্যাটের বাজারদর",
    "Explore typical apartment prices across covered neighborhoods. Search, sort, or select an area to calculate your property's value.": "বিভিন্ন এলাকার ফ্ল্যাটের গড় দাম দেখুন। দাম হিসাব করতে এলাকা সার্চ বা সিলেক্ট করুন।",
    "Search Neighborhood": "এলাকা খুঁজুন",
    "Area ↕": "এলাকা ↕",
    "Properties Analyzed ↕": "বিশ্লেষিত ফ্ল্যাট ↕",
    "Avg. ৳/sqft ↕": "গড় দাম (৳/বর্গফুট) ↕",
    "Price Category": "দামের ধরন",
    "Typical Price ↕": "গড় বাজারদর ↕",

    // About Page (about.html)
    "About BD Property Valuation": "বিডি প্রোপার্টি ভ্যালুয়েশন সম্পর্কে",
    "How Our Valuation Works": "আমাদের মূল্য নির্ধারণ পদ্ধতি কীভাবে কাজ করে",
    "Why Use Our Platform?": "কেন আমাদের প্ল্যাটফর্ম ব্যবহার করবেন?",
    "Contact Us": "যোগাযোগ করুন",
    "Send a Quick Message": "সরাসরি মেসেজ পাঠান",
    "Your Name": "আপনার নাম",
    "Phone or Email": "ফোন নম্বর বা ইমেইল",
    "Message": "বার্তা",
    "Send Message": "বার্তা পাঠান"
  };

  let currentLang = localStorage.getItem("site_lang") || "en";

  // Create Language Toggle Button in Header
  const navWrap = $(".nav-wrap");
  if (navWrap && !$("#lang-toggle")) {
    const langBtn = document.createElement("button");
    langBtn.id = "lang-toggle";
    langBtn.type = "button";
    langBtn.style.cssText = "padding: 5px 12px; border-radius: 6px; border: 1px solid #3b8b57; background: #e4f2e6; color: #1e4620; font-weight: 600; cursor: pointer; font-size: 13px; margin-left: 8px;";
    langBtn.textContent = currentLang === "en" ? "বাংলা" : "English";
    navWrap.appendChild(langBtn);

    langBtn.addEventListener("click", () => {
      currentLang = currentLang === "en" ? "bn" : "en";
      localStorage.setItem("site_lang", currentLang);
      location.reload();
    });
  }

  // Function to translate text nodes
  function applyTranslation(root = document.body) {
    if (currentLang !== "bn") return;
    document.documentElement.lang = "bn";
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null, false);
    let node;
    while ((node = walk.nextNode())) {
      const trimmed = node.nodeValue.trim();
      if (dict[trimmed]) {
        node.nodeValue = node.nodeValue.replace(trimmed, dict[trimmed]);
      }
    }
  }

  // Run initially and watch for dynamically loaded content (like property cards)
  applyTranslation();
  if (currentLang === "bn") {
    const observer = new MutationObserver((mutations) => {
      mutations.forEach((m) => m.addedNodes.forEach((n) => {
        if (n.nodeType === 1) applyTranslation(n);
      }));
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }
})();
