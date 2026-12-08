import React, { useState } from "react";
import "./cdashboard.css";
import YouTubeWorkspace from "./youtube/YouTubeWorkspace";
import InstagramWorkspace from "./instagram/InstagramWorkspace";
import CollaborationView from "./creator/CollaborationView";
import ReportsView from "./creator/ReportsView";
import SettingsView from "./creator/SettingsView";

export default function CreatorDashboard({ user: userProp, activeNav }) {
  const [activeMenu, setActiveMenu] = useState("Dashboard");
  const [user, setUser] = useState(userProp);
  const displayName = user?.full_name || user?.name || "Creator";
  const initials = displayName.split(" ").filter(Boolean).slice(0, 2)
    .map((part) => part[0].toUpperCase()).join("") || "C";

  const menuItems = [
    ["Dashboard", "⌂"],
    ["Analytics", "↗"],
    ["Content", "▧"],
    ["Audience", "♙"],
    ["Instagram", "📷"],
    ["Collaboration", "▣"],
    ["Reports", "▤"],
    ["Settings", "⚙"],
  ];

  return (
    <div className="ci-app">
      <aside className="ci-sidebar">
        <div className="ci-brand">
          <span className="ci-brand-mark">Q</span>
          <span>Creator<span className="ci-brand-purple">IQ</span></span>
        </div>

        <nav className="ci-nav">
          {menuItems.map(([name, icon]) => (
            <button
              key={name}
              className={`ci-nav-item ${activeMenu === name ? "selected" : ""}`}
              onClick={() => setActiveMenu(name)}
            >
              <span className="ci-nav-icon">{icon}</span>
              {name}
            </button>
          ))}
        </nav>

        <div className="ci-sidebar-bottom">
          <div className="ci-help-icon">?</div>
          <div>
            <strong>Need help?</strong>
            <small>Visit our help center</small>
          </div>
        </div>
      </aside>

      <main className="ci-main">
        <header className="ci-topbar">
          <span className="ci-mobile-brand">CreatorIQ</span>
          <div className="ci-topbar-right">
            <button className="ci-bell" aria-label="Notifications">
              ♧ <i />
            </button>
            <div className="ci-avatar">{initials}</div>
            <div className="ci-user">
              <strong>{displayName}</strong>
              <small>Creator</small>
            </div>
            <span className="ci-chevron">⌄</span>
          </div>
        </header>

        <nav className="ci-mobile-nav" aria-label="Sections">
          {menuItems.map(([name]) => (
            <button
              key={name}
              className={activeMenu === name ? "selected" : ""}
              onClick={() => setActiveMenu(name)}
            >
              {name}
            </button>
          ))}
        </nav>

        <div className="ci-content">
          <div className="ci-heading-row">
            <div>
              <div className="ci-breadcrumb">CREATOR WORKSPACE / <strong>{activeMenu.toUpperCase()}</strong></div>
              <h1>Welcome back, {displayName.split(" ")[0]} <span>✨</span></h1>
              <p className="ci-subtitle">{{
                Instagram: "Search and analyze public Instagram creators, engagement, and post performance.",
                Collaboration: "Track your brand deals and partnerships.",
                Reports: "Export a report built from your real YouTube data.",
                Settings: "Manage your profile and preferences.",
              }[activeMenu] || "Real analytics from your connected YouTube channel."}</p>
            </div>

          </div>

          {activeMenu === "Instagram" ? (
            <InstagramWorkspace />
          ) : activeMenu === "Collaboration" ? (
            <CollaborationView />
          ) : activeMenu === "Reports" ? (
            <ReportsView />
          ) : activeMenu === "Settings" ? (
            <SettingsView user={user} onUserUpdate={setUser} goTo={setActiveMenu} />
          ) : (
            <YouTubeWorkspace menu={activeMenu} />
          )}

          <footer className="ci-footer">
            <span>CreatorIQ Analytics</span>
            <span>Data from the YouTube Data API v3 · Unavailable metrics are never estimated</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
