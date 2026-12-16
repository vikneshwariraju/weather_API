
import { Bell, Search, CircleUserRound } from "lucide-react";

export default function Header({ activePage }) {
  return (
    <header className="header">
      <div>
        <span className="breadcrumb">Workspace /</span>
        <strong>{activePage}</strong>
      </div>

      <div className="header-actions">
        <div className="search-box">
          <Search size={17} />
          <input placeholder="Search..." />
        </div>

        <button className="icon-button" aria-label="Notifications">
          <Bell size={19} />
        </button>

        <div className="profile">
          <CircleUserRound size={27} />
          <div>
            <strong>Admin</strong>
            <span>API Owner</span>
          </div>
        </div>
      </div>
    </header>
  );
}
