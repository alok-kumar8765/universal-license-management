function renderLicenseCharts(regionDist, planDist) {
  const regionCtx = document.getElementById("regionChart");
  const planCtx = document.getElementById("planChart");

  if (regionCtx && window.Chart) {
    if (window._regionChartInstance) window._regionChartInstance.destroy();
    window._regionChartInstance = new Chart(regionCtx, {
      type: "bar",
      data: {
        labels: Object.keys(regionDist || {}),
        datasets: [{ label: "Users / Keys by Region", data: Object.values(regionDist || {}) }]
      },
      options: { responsive: true, scales: { y: { beginAtZero: true } } }
    });
  }

  if (planCtx && window.Chart) {
    if (window._planChartInstance) window._planChartInstance.destroy();
    window._planChartInstance = new Chart(planCtx, {
      type: "bar",
      data: {
        labels: Object.keys(planDist || {}),
        datasets: [{ label: "Licenses by Plan (Days)", data: Object.values(planDist || {}) }]
      },
      options: { responsive: true, scales: { y: { beginAtZero: true } } }
    });
  }
}

function licenseWorkbench() {
  return {
    search: "",
    regionFilter: "ALL",
    statusFilter: "all",
    planFilter: "",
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
    importResult: null,

    async loadSummary() {
      const params = new URLSearchParams();
      if (this.search.trim()) params.set("search", this.search.trim());
      if (this.regionFilter !== "ALL") params.set("region", this.regionFilter);
      if (this.statusFilter !== "all") params.set("status", this.statusFilter);
      if (this.planFilter) params.set("plan_days", this.planFilter);

      const res = await fetch(`/api/v1/analytics/summary?${params.toString()}`);
      if (res.ok) {
        this.summary = await res.json();
        renderLicenseCharts(this.summary.region_distribution, this.summary.plan_distribution);
      }
    },

    async generateKey() {
      const payload = {
        ...this.newKeyForm,
        plan_days: Number(this.newKeyForm.plan_days),
        max_devices: Number(this.newKeyForm.max_devices),
        is_trial: Number(this.newKeyForm.plan_days) === 7 || Boolean(this.newKeyForm.is_trial)
      };
      const res = await fetch("/api/v1/licenses/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        this.lastCreatedKey = await res.json();
        this.newKeyForm.client_email = "";
        await this.loadSummary();
      }
    },

    async revokeKey(licenseKey) {
      const res = await fetch("/api/v1/licenses/revoke", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ license_key: licenseKey })
      });
      if (res.ok) {
        await this.loadSummary();
      }
    },

    async uploadImportFile(event) {
      const file = event.target.files[0];
      if (!file) return;
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/v1/analytics/import", { method: "POST", body: fd });
      if (res.ok) {
        this.importResult = await res.json();
        await this.loadSummary();
      }
    }
  };
}