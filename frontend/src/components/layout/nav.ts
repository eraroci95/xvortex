import { BarChart3, Landmark, LayoutDashboard, LineChart, ShieldCheck, Sparkles, Wallet, type LucideIcon } from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  /** Shorter name for the mobile tab bar, where five labels share one row. */
  short?: string;
  icon: LucideIcon;
  adminOnly?: boolean;
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Command Center", short: "Home", icon: LayoutDashboard },
  { to: "/loans", label: "Loans", icon: Landmark },
  { to: "/market", label: "Market", icon: LineChart },
  { to: "/paper", label: "Paper Trading", short: "Paper", icon: Wallet },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/assistant", label: "Assistant", icon: Sparkles },
  { to: "/admin", label: "Users", icon: ShieldCheck, adminOnly: true },
];
