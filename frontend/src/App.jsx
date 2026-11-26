import React, { useEffect, useState } from 'react';
import { Auth } from './api/client';
import { API } from './api/endpoints';
import { Realtime } from './api/realtime';
import { Layout } from './components/Layout';
import { useToast } from './components/Toast';

// Auth pages
import { Login } from './pages/auth/Login';
import { Profile } from './pages/auth/Profile';

// Student pages
import { Board } from './pages/student/Board';
import { Tickets } from './pages/student/Tickets';

// Faculty pages
import { Desk } from './pages/faculty/Desk';
import { History } from './pages/faculty/History';
import { Timetable } from './pages/faculty/Timetable';
import { AcademicAssistant } from './pages/faculty/AcademicAssistant';

// Admin pages
import { Analytics } from './pages/admin/Analytics';
import { Appointments } from './pages/admin/Appointments';
import { FacultyDirectory } from './pages/admin/FacultyDirectory';
import { Overview } from './pages/admin/Overview';
import { StudentDirectory } from './pages/admin/StudentDirectory';

const DEFAULT_ROUTE = {
  STUDENT: 'board',
  FACULTY: 'desk',
  ADMIN: 'overview',
};

function getHashRoute() {
  const hash = window.location.hash.replace(/^#\/?/, '');
  return hash.split('?')[0] || '';
}

export function App() {
  const [user, setUser] = useState(() => Auth.user);
  const [currentRoute, setCurrentRoute] = useState(getHashRoute() || (user ? DEFAULT_ROUTE[user.role] : 'login'));
  const [isWsConnected, setIsWsConnected] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const toast = useToast();

  // Route sync with hash
  useEffect(() => {
    const handleHashChange = () => {
      const route = getHashRoute();
      if (!user) {
        setCurrentRoute('login');
        return;
      }
      if (!route) {
        const def = DEFAULT_ROUTE[user.role] || 'board';
        window.location.hash = `#/${def}`;
        setCurrentRoute(def);
      } else {
        setCurrentRoute(route);
      }
    };

    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, [user]);

  // Handle WebSocket and Unread Notifications
  useEffect(() => {
    if (!user) {
      setIsWsConnected(false);
      return;
    }

    Realtime.connect();

    const unsubWs = Realtime.onWsStatus((connected) => {
      setIsWsConnected(connected);
    });

    const loadUnread = async () => {
      try {
        const res = await API.unreadNotificationCount();
        setUnreadCount(res.unread_count || 0);
      } catch {}
    };
    loadUnread();

    const unsubNotif = Realtime.on('notification_created', (n) => {
      setUnreadCount((c) => c + 1);
      toast(`${n.title}: ${n.message}`);
    });

    return () => {
      unsubWs();
      unsubNotif();
    };
  }, [user]);

  const handleLogin = (newUser) => {
    setUser(newUser);
    const def = DEFAULT_ROUTE[newUser.role] || 'board';
    window.location.hash = `#/${def}`;
    setCurrentRoute(def);
  };

  const handleLogout = () => {
    Auth.clear();
    Realtime.disconnect();
    setUser(null);
    window.location.hash = '#/login';
    setCurrentRoute('login');
  };

  const handleNavigate = (route) => {
    window.location.hash = `#/${route}`;
    setCurrentRoute(route);
  };

  const handleUserUpdate = (updatedUser) => {
    setUser(updatedUser);
  };

  // If not authenticated, render Login page
  if (!user) {
    return <Login onLogin={handleLogin} />;
  }

  // Render current view
  const renderPage = () => {
    if (currentRoute === 'profile') {
      return <Profile user={user} onUserUpdate={handleUserUpdate} />;
    }

    if (user.role === 'STUDENT') {
      switch (currentRoute) {
        case 'board':
          return <Board user={user} onNavigate={handleNavigate} />;
        case 'tickets':
          return <Tickets user={user} onNavigate={handleNavigate} />;
        default:
          return <Board user={user} onNavigate={handleNavigate} />;
      }
    }

    if (user.role === 'FACULTY') {
      switch (currentRoute) {
        case 'desk':
          return <Desk user={user} />;
        case 'timetable':
          return <Timetable user={user} />;
        case 'history':
          return <History user={user} />;
        case 'academic-assistant':
          return <AcademicAssistant user={user} />;
        default:
          return <Desk user={user} />;
      }
    }

    if (user.role === 'ADMIN') {
      switch (currentRoute) {
        case 'overview':
          return <Overview />;
        case 'directory':
          return <FacultyDirectory />;
        case 'students':
          return <StudentDirectory />;
        case 'appointments':
          return <Appointments />;
        case 'analytics':
          return <Analytics />;
        default:
          return <Overview />;
      }
    }

    return <div>Page not found</div>;
  };

  return (
    <Layout
      user={user}
      currentRoute={currentRoute}
      onNavigate={handleNavigate}
      onLogout={handleLogout}
      isWsConnected={isWsConnected}
      unreadCount={unreadCount}
      setUnreadCount={setUnreadCount}
    >
      {renderPage()}
    </Layout>
  );
}
