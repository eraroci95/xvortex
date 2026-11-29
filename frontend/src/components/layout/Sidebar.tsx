import { NavLink } from "react-router-dom";
import { PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { useAuth } from "../../auth/AuthContext";
import { VortexMark } from "../ui/Vortex";
import { NAV_ITEMS } from "./nav";

interface Props {
  collapsed: boolean;
  onToggleCollapsed: () => void;
  onNavigate?: () => void;
  mobile?: boolean;
}

export function Sidebar({ collapsed, onToggleCollapsed, onNavigate, mobile = false }: Props) {
  const { user } = useAuth();
  const narrow = collapsed && !mobile;

  return (
    <nav aria-label="Main" className={`flex h-full flex-col border-r border-line/15 bg-panel ${narrow ? "w-[4.25rem]" : "w-60"} transition-[width] duration-200`}>
      <div className={`flex h-14 shrink-0 items-center gap-3 border-b border-line/15 ${narrow ? "justify-center" : "px-5"}`}>
        <VortexMark size={26} />
        <span className={`text-[1.0625rem] font-semibold tracking-tight ${narrow ? "sr-only" : ""}`}>XVORTEX</span>
        {mobile && (
          <button className="ml-auto rounded-lg p-2 text-dim hover:bg-fg/10 hover:text-fg" onClick={onNavigate} aria-label="Close menu">
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      <ul className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
        {NAV_ITEMS.filter((i) => !i.adminOnly || user?.is_admin).map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink to={to} end={to === "/"} onClick={onNavigate} title={narrow ? label : undefined}
              className={({ isActive }) =>
                `relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                  isActive
                    ? "bg-accent/10 font-medium text-accent before:absolute before:-left-2.5 before:bottom-1.5 before:top-1.5 before:w-[3px] before:rounded-r-full before:bg-accent"
                    : "text-dim hover:bg-fg/5 hover:text-fg"
                }`}>
              <Icon className="h-5 w-5 shrink-0" aria-hidden />
              <span className={narrow ? "sr-only" : ""}>{label}</span>
            </NavLink>
          </li>
        ))}
      </ul>

      {!mobile && (
        <div className="border-t border-line/15 p-2.5">
          <button className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-dim hover:bg-fg/5 hover:text-fg"
            onClick={onToggleCollapsed} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
            {collapsed ? <PanelLeftOpen className="h-5 w-5 shrink-0" aria-hidden /> : <PanelLeftClose className="h-5 w-5 shrink-0" aria-hidden />}
            {!narrow && <span>Collapse sidebar</span>}
          </button>
        </div>
      )}
    </nav>
  );
}
