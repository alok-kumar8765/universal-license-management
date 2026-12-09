function renderAllDashboardCharts(regionDist, planDist, licensesList) {
  const planCtx = document.getElementById("planBarChart");
  if (planCtx && window.Chart) {
    if (window._planBarChart) window._planBarChart.destroy();
    window._planBarChart = new Chart(planCtx, {
      type: "bar",
      data: {
        labels: ["7d", "30d", "90d", "180d", "365d"],
        datasets: [{
          label: "Licenses by Plan",
          data: [7, 30, 90, 180, 365].map(d => (planDist && planDist[`${d}d`]) || 0)
        }]
      },
      options: { responsive: true, scales: { y: { beginAtZero: true } } }
    });
  }

  const trendCtx = document.getElementById("trendLineChart");
  if (trendCtx && window.Chart) {
    if (window._trendLineChart) window._trendLineChart.destroy();
    const recent = (licensesList || []).slice(0, 10).reverse();
    window._trendLineChart = new Chart(trendCtx, {
      type: "line",
      data: {
        labels: recent.map((r, i) => r.license_key ? r.license_key.slice(0, 12) : `#${i + 1}`),
        datasets: [{
          label: "Plan Days Issued",
          data: recent.map(r => Number(r.plan_days || 0)),
          tension: 0.3
        }]
      },
      options: { responsive: true, scales: { y: { beginAtZero: true } } }
    });
  }

  const regionCtx = document.getElementById("regionPieChart");
  if (regionCtx && window.Chart) {
    if (window._regionPieChart) window._regionPieChart.destroy();
    const keys = Object.keys(regionDist || {});
    window._regionPieChart = new Chart(regionCtx, {
      type: "pie",
      data: {
        labels: keys.length ? keys : ["No Data"],
        datasets: [{
          label: "Users / Keys by Region",
          data: keys.length ? keys.map(k => regionDist[k]) : [1]
        }]
      },
      options: { responsive: true }
    });
  }
}

function licenseWorkbench() {
  return {
    search: "",
    regionFilter: "ALL",
    statusFilter: "all",
    planFilter: "",
    popup: { open: false, success: true, title: "", message: "" },
    newKeyForm: {
      product_slug: "my-tool",
      plan_days: 30,
      client_email: "",
      region: "IN-UP",
      max_devices: 1,
      is_trial: false
    },
    lastCreatedKey: null,
    summary: {
      total_licenses: 0,
      new_keys_7d: 0,
      expiring_soon_count: 0,
      expiring_soon: [],
      region_distribution: {},
      plan_distribution: {},
      licenses: []
    },

    showPopup(success, title, message) {
      this.popup = { open: true, success, title, message };
    },

    async loadSummary() {
      const params = new URLSearchParams();
      if (this.search.trim()) params.set("search", this.search.trim());
      if (this.regionFilter !== "ALL") params.set("region", this.regionFilter);
      if (this.statusFilter !== "all") params.set("status", this.statusFilter);
      if (this.planFilter) params.set("plan_days", this.planFilter);

      const res = await fetch(`/api/v1/analytics/summary?${params.toString()}`);
      if (res.ok) {
        this.summary = await res.json();
        renderAllDashboardCharts(this.summary.region_distribution, this.summary.plan_distribution, this.summary.licenses);
      }
    },

    async generateKey() {
      const planNum = Number(this.newKeyForm.plan_days);
      const devicesNum = Number(this.newKeyForm.max_devices);
      const slug = (this.newKeyForm.product_slug || "").trim().replace(/[^a-zA-Z0-9_-]/g, "-") || "my-tool";
      const email = (this.newKeyForm.client_email || "").trim();
      const region = ((this.newKeyForm.region || "IN-UP").trim() || "IN-UP").toUpperCase();

      if (!email || !email.includes("@")) {
        this.showPopup(false, "Validation Error", "Please enter a valid client email address (e.g. client@example.com).");
        return;
      }

      const payload = {
        product_slug: slug,
        plan_days: planNum,
        client_email: email,
        region: region.length >= 2 ? region : "IN-UP",
        max_devices: Number.isFinite(devicesNum) && devicesNum >= 1 ? Math.min(50, devicesNum) : 1,
        is_trial: planNum === 7 || Boolean(this.newKeyForm.is_trial)
      };

      const res = await fetch("/api/v1/licenses/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (res.ok) {
        this.lastCreatedKey = data;
        this.newKeyForm.client_email = "";
        await this.loadSummary();
        this.showPopup(true, "License Key Generated", `Key: ${data.license_key} (${data.plan_days} days)`);
      } else {
        const msg = Array.isArray(data.detail)
          ? data.detail.map(e => `${(e.loc || []).join(".")}: ${e.msg}`).join(" | ")
          : (data.detail || `Error ${res.status}`);
        this.showPopup(false, "Key Generation Failed", msg);
      }
    },

    async revokeKey(licenseKey) {
      const res = await fetch("/api/v1/licenses/revoke", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ license_key: licenseKey })
      });
      const data = await res.json();
      if (res.ok) {
        await this.loadSummary();
        this.showPopup(true, "License Revoked", `Key ${licenseKey} is now ${data.status}.`);
      } else {
        this.showPopup(false, "Revoke Failed", data.detail || "Unable to revoke key.");
      }
    }
  };
}