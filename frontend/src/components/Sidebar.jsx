
import {
  LayoutDashboard,
  CloudSun,
  Code2,
  KeyRound,
  Users,
  ChartNoAxesCombined,
  BookOpen,
  Settings,
  ShieldCheck
} from "lucide-react";

const menuItems = [
  { name: "Overview", icon: LayoutDashboard },
  { name: "API Explorer", icon: Code2 },
  { name: "Weather", icon: CloudSun },
  { name: "API Keys", icon: KeyRound },
  { name: "Consumers", icon: Users },
  { name: "Analytics", icon: ChartNoAxesCombined },
  { name: "Documentation", icon: BookOpen },
  { name: "Settings", icon: Settings }
];

export default function Sidebar({ activePage, setActivePage }) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-icon">
          <CloudSun size={25} />
        </div>
        <div>
          <h2>WeatherHub</h2>
          <span>Developer Portal</span>
        </div>
      </div>

      <div className="menu-label">WORKSPACE</div>

      <nav className="sidebar-menu">
        {menuItems.map((item) => {
          const Icon = item.icon;

          return (
            <button
              key={item.name}
              className={
                activePage === item.name
                  ? "menu-item active"
                  : "menu-item"
              }
              onClick={() => setActivePage(item.name)}
            >
              <Icon size={19} />
              <span>{item.name}</span>
            </button>
          );
        })}
      </nav>

      <div className="sidebar-bottom">
        <ShieldCheck size={19} />
        <div>
          <strong>API Protected</strong>
          <span>Secure environment</span>
        </div>
      </div>
    </aside>
  );
}
