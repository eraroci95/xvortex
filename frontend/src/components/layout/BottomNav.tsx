import { NavLink } from "react-router-dom";
import { Menu } from "lucide-react";
import { NAV_ITEMS } from "./nav";

/** Phone navigation: the four pages used most, and More for the rest. Hidden from the large-screen sidebar layout up. */
export function BottomNav({ onMore }: { onMore: () => void }) {
  const items = NAV_ITEMS.filter((i) => !i.adminOnly).slice(0, 4);
  const base = "relative flex flex-1 flex-col items-center justify-center gap-1 px-1 py-2.5 text-[0.6875rem] leading-none transition-colors";

  return (
    <nav aria-label="Primary" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-line/15 bg-panel pb-[env(safe-area-inset-bottom)] lg:hidden print:hidden">
      {items.map(({ to, label, short, icon: Icon }) => (
        <NavLink key={to} to={to} end={to === "/"}
          className={({ isActive }) =>
            `${base} ${isActive ? "font-medium text-accent before:absolute before:inset-x-6 before:top-0 before:h-0.5 before:rounded-b-full before:bg-accent" : "text-dim hover:text-fg"}`}>
          <Icon className="h-5 w-5" aria-hidden />
          <span aria-hidden={short ? true : undefined}>{short ?? label}</span>
          {short && <span className="sr-only">{label}</span>}
        </NavLink>
      ))}
      <button type="button" onClick={onMore} className={`${base} text-dim hover:text-fg`}>
        <Menu className="h-5 w-5" aria-hidden />
        <span>More</span>
      </button>
    </nav>
  );
}
