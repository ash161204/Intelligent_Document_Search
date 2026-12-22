import { createContext, useContext, useEffect, useRef, useState } from "react";
import { Link, Navigate, Outlet, Route, Routes } from "react-router-dom";
import { ApiError, api, messageOf, type User } from "./api";
import AuthPage from "./pages/AuthPage";
import LibraryPage from "./pages/LibraryPage";
import ManualPage from "./pages/ManualPage";

interface Session {
  user: User | null;
  setUser: (user: User | null) => void;
}
const SessionContext = createContext<Session>({ user: null, setUser: () => {} });
export const useSession = () => useContext(SessionContext);

function AccountMenu() {
  const { user, setUser } = useSession();
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");

  async function leave(action: () => Promise<void>) {
    try {
      await action();
      setUser(null);
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <nav className="account" aria-label="Account">
      <span className="account-email">{user?.email}</span>
      <button className="link" onClick={() => dialog.current?.showModal()}>
        Delete account
      </button>
      <button className="link" onClick={() => leave(api.logOut)}>
        Log out
      </button>
      <dialog ref={dialog} aria-labelledby="delete-account">
        <h2 id="delete-account">Delete your account?</h2>
        <p>Your account, manuals and everything read from them will be deleted now. This can't be undone.</p>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="actions">
          <button className="button" onClick={() => dialog.current?.close()}>
            Keep account
          </button>
          <button className="button danger" onClick={() => leave(api.deleteAccount)}>
            Delete account
          </button>
        </div>
      </dialog>
    </nav>
  );
}

function SignedIn() {
  const { user } = useSession();
  if (!user) return <Navigate to="/login" replace />;
  return (
    <>
      <header className="bar">
        <Link to="/" className="brand">
          Tech<b>Fix</b>
        </Link>
        <AccountMenu />
      </header>
      <Outlet />
    </>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [error, setError] = useState("");

  useEffect(() => {
    api.me().then(setUser, (e) => {
      if (e instanceof ApiError && e.status === 401) setUser(null);
      else setError(messageOf(e));
    });
  }, []);

  if (error)
    return (
      <main className="center">
        <p role="alert">{error}</p>
        <button className="button" onClick={() => window.location.reload()}>
          Try again
        </button>
      </main>
    );
  if (user === undefined) return <main className="center muted">Loading…</main>;

  return (
    <SessionContext.Provider value={{ user, setUser }}>
      <Routes>
        <Route path="/login" element={<AuthPage key="login" mode="login" />} />
        <Route path="/signup" element={<AuthPage key="signup" mode="signup" />} />
        <Route element={<SignedIn />}>
          <Route path="/" element={<LibraryPage />} />
          <Route path="/manuals/:id" element={<ManualPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </SessionContext.Provider>
  );
}
