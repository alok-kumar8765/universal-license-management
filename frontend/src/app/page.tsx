"use client";

import React, { useCallback, useEffect, useState } from "react";
import { KeyRound, Layers, ShieldCheck, RefreshCw, PlusCircle, Ban } from "lucide-react";
import { ApiClientError, ulmsApi } from "@/lib/api";
import type { LicenseItem, PortalRole, ProductItem } from "@/types/ulms";

export default function UlmsDashboardPage() {
  const [roleView, setRoleView] = useState<PortalRole>("developer");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [accessToken, setAccessToken] = useState<string | null>(null);

  const [products, setProducts] = useState<ProductItem[]>([]);
  const [licenses, setLicenses] = useState<LicenseItem[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>("");

  const [productName, setProductName] = useState<string>("");
  const [productSlug, setProductSlug] = useState<string>("");
  const [selectedProductId, setSelectedProductId] = useState<string>("");
  const [customerEmail, setCustomerEmail] = useState<string>("");
  const [lastIssuedKey, setLastIssuedKey] = useState<string | null>(null);

  const notify = (msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(null), 4000);
  };

  const refreshData = useCallback(async (token: string) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [prods, lics] = await Promise.all([
        ulmsApi.listProducts(token),
        ulmsApi.listLicenses(token),
      ]);
      setProducts(prods);
      setLicenses(lics);
      if (prods.length > 0 && !selectedProductId) {
        setSelectedProductId(prods[0].id);
      }
    } catch (err) {
      const message = err instanceof ApiClientError ? err.message : "Failed to load dashboard data";
      setErrorMsg(message);
    } finally {
      setLoading(false);
    }
  }, [selectedProductId]);

  useEffect(() => {
    if (accessToken) {
      void refreshData(accessToken);
    }
  }, [accessToken, refreshData]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);
    try {
      const tokens = await ulmsApi.login(email, password);
      setAccessToken(tokens.access_token);
      notify("Signed in to ULMS");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  const handleCreateProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const created = await ulmsApi.createProduct(accessToken, {
        name: productName.trim(),
        slug: productSlug.trim().toLowerCase(),
      });
      setProductName("");
      setProductSlug("");
      setSelectedProductId(created.id);
      notify(`Created product ${created.name}`);
      await refreshData(accessToken);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Product creation failed");
    } finally {
      setLoading(false);
    }
  };

  const handleIssueLicense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !selectedProductId) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await ulmsApi.issueLicense(accessToken, {
        product_id: selectedProductId,
        customer_email: customerEmail.trim() || undefined,
        license_type: "time_based",
        duration_days: 30,
        max_devices: 2,
      });
      setLastIssuedKey(res.license_key);
      setCustomerEmail("");
      notify("Issued signed license key");
      await refreshData(accessToken);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "License issuance failed");
    } finally {
      setLoading(false);
    }
  };

  const handleRevoke = async (licenseId: string) => {
    if (!accessToken) return;
    try {
      await ulmsApi.revokeLicense(accessToken, licenseId, "Revoked from console");
      notify("License revoked");
      await refreshData(accessToken);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Revocation failed");
    }
  };

  const filteredLicenses = licenses.filter((item) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      item.license_key_prefix.toLowerCase().includes(q) ||
      item.status.toLowerCase().includes(q) ||
      (item.customer_email || "").toLowerCase().includes(q)
    );
  });

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/80 px-6 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-6 w-6 text-emerald-400" />
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Universal License Management System</h1>
            <p className="text-xs text-slate-400">Ed25519 Signed Entitlements · Multi-Tenant Control Plane</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {(["admin", "developer", "customer"] as PortalRole[]).map((role) => (
            <button
              key={role}
              type="button"
              onClick={() => setRoleView(role)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium capitalize transition ${
                roleView === role
                  ? "bg-emerald-500 text-slate-950"
                  : "bg-slate-800 text-slate-300 hover:bg-slate-700"
              }`}
            >
              {role} view
            </button>
          ))}
          {accessToken && (
            <button
              type="button"
              onClick={() => void refreshData(accessToken)}
              className="ml-2 inline-flex items-center gap-1.5 rounded-md bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Sync
            </button>
          )}
        </div>
      </header>

      {toastMsg && (
        <div className="mx-auto max-w-6xl px-6 pt-4">
          <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-200">
            {toastMsg}
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="mx-auto max-w-6xl px-6 pt-4">
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-200">
            {errorMsg}
          </div>
        </div>
      )}

      <main className="mx-auto max-w-6xl px-6 py-8 space-y-8">
        {!accessToken ? (
          <section className="max-w-md rounded-xl border border-slate-800 bg-slate-900 p-6 space-y-4">
            <h2 className="text-base font-semibold">Sign in to {roleView.toUpperCase()} portal</h2>
            <form onSubmit={handleLogin} className="space-y-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Email</label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Password</label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-md bg-emerald-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                {loading ? "Signing in..." : "Sign In"}
              </button>
            </form>
          </section>
        ) : (
          <>
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
                <div className="flex items-center justify-between text-slate-400 text-xs">
                  <span>Active Portal</span>
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                </div>
                <p className="mt-2 text-2xl font-semibold capitalize">{roleView}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
                <div className="flex items-center justify-between text-slate-400 text-xs">
                  <span>Products</span>
                  <Layers className="h-4 w-4 text-sky-400" />
                </div>
                <p className="mt-2 text-2xl font-semibold">{products.length}</p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
                <div className="flex items-center justify-between text-slate-400 text-xs">
                  <span>Issued Licenses</span>
                  <KeyRound className="h-4 w-4 text-amber-400" />
                </div>
                <p className="mt-2 text-2xl font-semibold">{licenses.length}</p>
              </div>
            </section>

            {roleView !== "customer" && (
              <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <form
                  onSubmit={handleCreateProduct}
                  className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-3"
                >
                  <h3 className="text-sm font-semibold flex items-center gap-2">
                    <PlusCircle className="h-4 w-4 text-emerald-400" />
                    Register Software Product
                  </h3>
                  <input
                    type="text"
                    required
                    placeholder="Product Name (e.g., Desktop Studio Pro)"
                    value={productName}
                    onChange={(e) => setProductName(e.target.value)}
                    className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  />
                  <input
                    type="text"
                    required
                    placeholder="Slug (e.g., desktop-studio-pro)"
                    value={productSlug}
                    onChange={(e) => setProductSlug(e.target.value)}
                    className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    className="rounded-md bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
                  >
                    Create Product
                  </button>
                </form>

                <form
                  onSubmit={handleIssueLicense}
                  className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-3"
                >
                  <h3 className="text-sm font-semibold flex items-center gap-2">
                    <KeyRound className="h-4 w-4 text-amber-400" />
                    Issue 30-Day License Key
                  </h3>
                  <select
                    value={selectedProductId}
                    onChange={(e) => setSelectedProductId(e.target.value)}
                    className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  >
                    <option value="">Select product...</option>
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({p.slug})
                      </option>
                    ))}
                  </select>
                  <input
                    type="email"
                    placeholder="Customer email (optional)"
                    value={customerEmail}
                    onChange={(e) => setCustomerEmail(e.target.value)}
                    className="w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    className="rounded-md bg-amber-400 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-300"
                  >
                    Generate License Key
                  </button>
                  {lastIssuedKey && (
                    <div className="rounded-md border border-amber-400/40 bg-amber-400/10 p-3 text-xs font-mono text-amber-200 break-all">
                      Plaintext Key (shown once): {lastIssuedKey}
                    </div>
                  )}
                </form>
              </section>
            )}

            <section className="rounded-xl border border-slate-800 bg-slate-900 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3 className="text-sm font-semibold">Licenses</h3>
                <input
                  type="text"
                  placeholder="Filter by key prefix, status, or email..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs w-64"
                />
              </div>

              {loading ? (
                <p className="text-xs text-slate-400">Loading licenses...</p>
              ) : filteredLicenses.length === 0 ? (
                <p className="text-xs text-slate-400">No licenses match the current filter.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 text-slate-400">
                      <tr>
                        <th className="py-2 pr-4">Key Prefix</th>
                        <th className="py-2 pr-4">Type</th>
                        <th className="py-2 pr-4">Status</th>
                        <th className="py-2 pr-4">Max Devices</th>
                        <th className="py-2 pr-4">Customer</th>
                        <th className="py-2 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {filteredLicenses.map((lic) => (
                        <tr key={lic.id}>
                          <td className="py-2.5 pr-4 font-mono">{lic.license_key_prefix}</td>
                          <td className="py-2.5 pr-4">{lic.license_type}</td>
                          <td className="py-2.5 pr-4 uppercase">{lic.status}</td>
                          <td className="py-2.5 pr-4">{lic.max_devices}</td>
                          <td className="py-2.5 pr-4">{lic.customer_email || "—"}</td>
                          <td className="py-2.5 text-right">
                            {roleView !== "customer" && lic.status !== "revoked" && (
                              <button
                                type="button"
                                onClick={() => void handleRevoke(lic.id)}
                                className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2.5 py-1 text-rose-200 hover:bg-rose-500/30"
                              >
                                <Ban className="h-3 w-3" />
                                Revoke
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}