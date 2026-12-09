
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
          data: [7, 30, 90, 180, 365].map(
            d => (planDist && planDist[`${d}d`]) || 0
          )
        }]
      },
      options: {
        responsive: true,
        scales: {
          y: { beginAtZero: true }
        }
      }
    });
  }

  const trendCtx = document.getElementById("trendLineChart");

  if (trendCtx && window.Chart) {
    if (window._trendLineChart) window._trendLineChart.destroy();

    const recent = (licensesList || []).slice(0, 10).reverse();

    window._trendLineChart = new Chart(trendCtx, {
      type: "line",
      data: {
        labels: recent.map(
          (r, i) => r.license_key
            ? r.license_key.slice(0, 12)
            : `#${i + 1}`
        ),
        datasets: [{
          label: "Plan Days Issued",
          data: recent.map(r => Number(r.plan_days || 0)),
          tension: 0.3
        }]
      },
      options: {
        responsive: true,
        scales: {
          y: { beginAtZero: true }
        }
      }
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
      options: {
        responsive: true
      }
    });
  }
}


function licenseWorkbench() {
  return {
    search: "",
    regionFilter: "ALL",
    statusFilter: "all",
    planFilter: "",

    // Device management state
    deviceLicenseKey: "",
    deviceRows: [],
    deviceStatusMsg: "",
    deviceLoading: false,
    deviceRevoking: false,

    popup: {
      open: false,
      success: true,
      title: "",
      message: ""
    },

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
      this.popup = {
        open: true,
        success,
        title,
        message
      };
    },


    async loadSummary() {
      try {
        const params = new URLSearchParams();

        if (this.search.trim()) {
          params.set("search", this.search.trim());
        }

        if (this.regionFilter !== "ALL") {
          params.set("region", this.regionFilter);
        }

        if (this.statusFilter !== "all") {
          params.set("status", this.statusFilter);
        }

        if (this.planFilter) {
          params.set("plan_days", this.planFilter);
        }

        const res = await fetch(
          `/api/v1/analytics/summary?${params.toString()}`
        );

        const data = await res.json().catch(() => ({}));

        if (!res.ok) {
          throw new Error(
            data.detail || `Unable to load summary (${res.status})`
          );
        }

        this.summary = data;

        renderAllDashboardCharts(
          this.summary.region_distribution,
          this.summary.plan_distribution,
          this.summary.licenses
        );

      } catch (error) {
        this.showPopup(
          false,
          "Dashboard Error",
          error.message || "Unable to load dashboard summary."
        );
      }
    },


    async generateKey() {
      const planNum = Number(this.newKeyForm.plan_days);
      const devicesNum = Number(this.newKeyForm.max_devices);

      const slug = (this.newKeyForm.product_slug || "")
        .trim()
        .replace(/[^a-zA-Z0-9_-]/g, "-") || "my-tool";

      const email = (this.newKeyForm.client_email || "").trim();

      const region = (
        (this.newKeyForm.region || "IN-UP").trim() || "IN-UP"
      ).toUpperCase();

      if (!email || !email.includes("@")) {
        this.showPopup(
          false,
          "Validation Error",
          "Please enter a valid client email address."
        );
        return;
      }

      if (!Number.isInteger(planNum) || planNum <= 0) {
        this.showPopup(
          false,
          "Validation Error",
          "Please select a valid license plan."
        );
        return;
      }

      if (!Number.isFinite(devicesNum) || devicesNum < 1) {
        this.showPopup(
          false,
          "Validation Error",
          "Maximum devices must be at least 1."
        );
        return;
      }

      const payload = {
        product_slug: slug,
        plan_days: planNum,
        client_email: email,
        region: region.length >= 2 ? region : "IN-UP",
        max_devices: Math.min(50, Math.floor(devicesNum)),
        is_trial: planNum === 7 || Boolean(this.newKeyForm.is_trial)
      };

      try {
        const res = await fetch("/api/v1/licenses/generate", {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify(payload)
        });

        const data = await res.json().catch(() => ({}));

        if (res.ok) {
          this.lastCreatedKey = data;
          this.newKeyForm.client_email = "";

          await this.loadSummary();

          this.showPopup(
            true,
            "License Key Generated",
            `Key: ${data.license_key} (${data.plan_days} days)`
          );

        } else {
          const msg = Array.isArray(data.detail)
            ? data.detail.map(
                e => `${(e.loc || []).join(".")}: ${e.msg}`
              ).join(" | ")
            : (data.detail || `Error ${res.status}`);

          this.showPopup(
            false,
            "Key Generation Failed",
            msg
          );
        }

      } catch (error) {
        this.showPopup(
          false,
          "Network Error",
          error.message || "Unable to generate license."
        );
      }
    },


    async revokeKey(licenseKey) {
      if (!licenseKey) return;

      if (!window.confirm(
        `Are you sure you want to revoke license ${licenseKey}?`
      )) {
        return;
      }

      try {
        const res = await fetch("/api/v1/licenses/revoke", {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            license_key: licenseKey
          })
        });

        const data = await res.json().catch(() => ({}));

        if (res.ok) {
          await this.loadSummary();

          this.showPopup(
            true,
            "License Revoked",
            `Key ${licenseKey} is now ${data.status}.`
          );

        } else {
          this.showPopup(
            false,
            "Revoke Failed",
            data.detail || "Unable to revoke key."
          );
        }

      } catch (error) {
        this.showPopup(
          false,
          "Network Error",
          error.message || "Unable to revoke license."
        );
      }
    },


    // Load devices bound to a particular license
    async inspectLicenseDevices(licenseKey) {
      const cleanKey = (
        licenseKey || this.deviceLicenseKey || ""
      ).trim();

      this.deviceLicenseKey = cleanKey;
      this.deviceStatusMsg = "";

      if (!cleanKey) {
        this.deviceRows = [];
        this.deviceStatusMsg =
          "Enter or select a license key to load bound devices.";
        return;
      }

      if (this.deviceLoading) return;

      this.deviceLoading = true;

      try {
        const res = await fetch(
          `/api/v1/licenses/${encodeURIComponent(cleanKey)}/devices`
        );

        const data = await res.json().catch(() => ({}));

        if (!res.ok) {
          throw new Error(
            data.detail || `Unable to load devices (${res.status}).`
          );
        }

        if (!Array.isArray(data)) {
          throw new Error("Invalid device list response from server.");
        }

        this.deviceRows = data;

        if (this.deviceRows.length === 0) {
          this.deviceStatusMsg =
            `No device activations found for ${cleanKey}.`;
        } else {
          this.deviceStatusMsg =
            `${this.deviceRows.length} device activation(s) found.`;
        }

      } catch (error) {
        this.deviceRows = [];

        this.deviceStatusMsg =
          error.message || "Unable to load devices.";

        this.showPopup(
          false,
          "Device Lookup Failed",
          this.deviceStatusMsg
        );

      } finally {
        this.deviceLoading = false;
      }
    },


    // Revoke a specific machine from a license
    async revokeBoundDevice(licenseKey, machineId) {
      const cleanKey = (
        licenseKey || this.deviceLicenseKey || ""
      ).trim();

      const cleanMachineId = (machineId || "").trim();

      if (!cleanKey || !cleanMachineId) {
        this.showPopup(
          false,
          "Validation Error",
          "License key and machine ID are required."
        );
        return;
      }

      if (this.deviceRevoking) return;

      if (!window.confirm(
        `Are you sure you want to revoke device ${cleanMachineId}?`
      )) {
        return;
      }

      this.deviceRevoking = true;

      try {
        const res = await fetch(
          "/api/v1/licenses/devices/revoke",
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json"
            },
            body: JSON.stringify({
              license_key: cleanKey,
              machine_id: cleanMachineId
            })
          }
        );

        const data = await res.json().catch(() => ({}));

        if (!res.ok) {
          throw new Error(
            data.detail ||
            `Unable to revoke machine (${res.status}).`
          );
        }

        await this.inspectLicenseDevices(cleanKey);
        await this.loadSummary();

        this.showPopup(
          true,
          "Device Revoked",
          `Machine ${cleanMachineId} revoked for ${cleanKey}.`
        );

      } catch (error) {
        this.showPopup(
          false,
          "Device Revoke Failed",
          error.message || "Unable to revoke device."
        );

      } finally {
        this.deviceRevoking = false;
      }
    }

  };
}
