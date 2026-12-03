export type PortalRole = "admin" | "developer" | "customer";

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface ProductItem {
  id: string;
  developer_id: string;
  slug: string;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
}

export interface LicenseItem {
  id: string;
  product_id: string;
  plan_id: string | null;
  customer_email: string | null;
  license_key_prefix: string;
  license_type: "trial" | "time_based" | "lifetime" | "custom";
  status: "pending" | "trial" | "active" | "expired" | "revoked" | "suspended" | "deactivated";
  max_devices: number;
  features: Record<string, unknown>;
  starts_at: string | null;
  expires_at: string | null;
  created_at: string;
}

export interface IssuedLicenseResponse {
  license: LicenseItem;
  license_key: string;
}