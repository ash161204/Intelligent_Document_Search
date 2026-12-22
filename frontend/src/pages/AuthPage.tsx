import { useState, type FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";
import { api, messageOf } from "../api";
import { useSession } from "../App";

export default function AuthPage({ mode }: { mode: "login" | "signup" }) {
  const { user, setUser } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  if (user?.email) return <Navigate to="/" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      setUser(await (signup ? api.signUp : api.logIn)(email.trim(), password));
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <section className="pitch">
        <p className="brand">
          Tech<b>Fix</b>
        </p>
        <h1>Describe the problem. Get the page that fixes it.</h1>
        <figure className="example" aria-label="Example">
          <p className="example-query">Water stays in the drum</p>
          <div className="example-hit">
            <span className="page-tag">7</span>
            <p>
              <strong>Troubleshooting: Water stays in the drum</strong>
              Check that the drain hose is not bent or squashed behind the machine. Clean the drain filter.
            </p>
          </div>
        </figure>
      </section>

      <section className="auth-form">
        {!user && (
          <div className="try">
            <Link className="button primary" to="/demo">
              Try it now, no account needed
            </Link>
            <p className="muted">Opens with three sample manuals.</p>
          </div>
        )}
        <form onSubmit={submit}>
          <h2>{signup ? "Create your account" : "Log in"}</h2>
          {user && signup && <p className="muted">Your manuals and conversations stay with you.</p>}
          <label>
            Email
            <input type="email" autoComplete="email" required autoFocus={!!user} value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete={signup ? "new-password" : "current-password"}
              required
              minLength={signup ? 8 : undefined}
              aria-describedby={signup ? "password-hint" : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {signup && (
              <small id="password-hint" className="muted">
                At least 8 characters
              </small>
            )}
          </label>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <button className={user ? "button primary" : "button"} disabled={busy}>
            {signup ? "Create account" : "Log in"}
          </button>
          <p className="muted">
            {signup ? "Already have an account? " : "New here? "}
            <Link to={signup ? "/login" : "/signup"}>{signup ? "Log in" : "Create an account"}</Link>
          </p>
        </form>
      </section>
    </main>
  );
}
