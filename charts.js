// Shared colours, formatters and Chart.js defaults.
(function () {
  const css = getComputedStyle(document.documentElement);
  const v = n => css.getPropertyValue(n).trim();
  const SANS = 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';

  window.C = {
    ink: "#1f2328", inkSoft: "#4b525a", inkFaint: "#6f767e",
    line: "#c3c8cd", grid: "rgba(31,35,40,.13)", paper: "#f2f3f4",
    // "green" names kept for the page scripts; values are the teal ramp set in styles.css
    green: v("--green") || "#0d7680", greenL: v("--green-l") || "#5fa3a8",
    greenD: v("--green-d") || "#074f55",
    gold: v("--gold") || "#c98a2b", goldL: v("--gold-l") || "#e3bf86",
    grant: "#0d7680", refuse: "#990f3d", pending: "#c98a2b",
    nation: { England: "#1d3557", Scotland: "#0f8b8d", Wales: "#c1121f", "Northern Ireland": "#6a4c93", NI: "#6a4c93" },
    party: {
      Con: "#0087dc", Lab: "#e4003b", LibDem: "#d06f00", "Lib Dem": "#d06f00",
      SNP: "#d4b500", Plaid: "#0a8f77", Green: "#02a95b", Reform: "#12b6cf",
      "Sinn Fein": "#326760", DUP: "#b81e26",
      "Other/Ind": "#9b9b9b", "Nationalist (pre-2007)": "#7a6f9b",
    },
    tech: {
      "Solar Photovoltaics": "#dd9c1c", Solar: "#dd9c1c",
      "Wind Onshore": "#2e7fb8", OnshoreWind: "#2e7fb8",
      "Wind Offshore": "#1e3a63", OffshoreWind: "#1e3a63",
      Battery: "#6a4c93",
    },
  };

  // Number helpers
  window.fmt = {
    n: x => (x == null ? "—" : Number(x).toLocaleString("en-GB")),
    gw: mw => (mw == null ? "—" : (mw / 1000).toLocaleString("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 })),
    pct: x => (x == null ? "—" : Number(x).toFixed(1) + "%"),
  };

  // Which REPD extract the data was built from (set by the build scripts), written
  // into every <span class="extract"> so source lines never go stale.
  const extract = (window.FLOW && window.FLOW.extract) || "";
  document.querySelectorAll(".extract").forEach(e => { e.textContent = extract; });

  if (window.Chart) {
    Chart.defaults.font.family = SANS;
    Chart.defaults.font.size = 12;
    Chart.defaults.color = C.inkSoft;
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.legend.labels.boxHeight = 8;
    Chart.defaults.plugins.legend.labels.padding = 14;
    Chart.defaults.plugins.legend.labels.color = C.inkSoft;
    Chart.defaults.plugins.tooltip.backgroundColor = "#ffffff";
    Chart.defaults.plugins.tooltip.titleColor = C.ink;
    Chart.defaults.plugins.tooltip.bodyColor = C.inkSoft;
    Chart.defaults.plugins.tooltip.borderColor = C.ink;
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = { x: 10, y: 8 };
    Chart.defaults.plugins.tooltip.cornerRadius = 0;
    Chart.defaults.plugins.tooltip.titleFont = { weight: "600", size: 12 };
    Chart.defaults.plugins.tooltip.bodyFont = { size: 12 };
    Chart.defaults.plugins.tooltip.boxPadding = 4;
    Chart.defaults.plugins.tooltip.caretSize = 4;
    Chart.defaults.maintainAspectRatio = false;
    Chart.defaults.animation.duration = 300;
  }

  // Category labels on horizontal bar charts: on a narrow screen, break long labels over
  // several lines so the axis does not clip them. Use as ticks: { callback: wrapTick }.
  window.wrapTick = function (value) {
    const l = this.getLabelForValue(value);
    if (window.innerWidth > 600 || typeof l !== "string" || l.length <= 13) return l;
    const lines = []; let cur = "";
    l.split(" ").forEach(w => {
      if (cur && (cur + " " + w).length > 13) { lines.push(cur); cur = w; }
      else cur = cur ? cur + " " + w : w;
    });
    if (cur) lines.push(cur);
    return lines;
  };

  // grid/axis styling shortcut
  window.axis = (opts = {}) => ({
    grid: { color: C.grid, drawTicks: false },
    border: { display: false },
    ...opts,
    ticks: { padding: 6, font: { size: 12 }, ...(opts.ticks || {}) },
    ...(opts.title ? { title: { font: { size: 12 }, color: C.inkFaint, ...opts.title } } : {}),
  });
})();
