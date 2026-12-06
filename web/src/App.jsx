import { useEffect, useState } from "react";
import "./App.css";

const API = "http://127.0.0.1:8000";

const HEROES = ["elephant", "owl", "turtle", "bunny"];
const PLACES = ["forest", "seaside", "starry_sky"];
const MINUTES = [5, 10, 15];
const GOALS = {
  own_room: "Sleeping in own room",
  dark: "Calm when lights go off",
  new_sibling: "Welcoming a new sibling",
  new_school: "Ready for a new school",
  earlier_bedtime: "An earlier bedtime",
  sharing: "Enjoying sharing",
};

// One helper for every API call. Adds the login token when we have one.
async function call(path, { body, method, token } = {}) {
  const res = await fetch(`${API}${path}`, {
    method: method || (body ? "POST" : "GET"),
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : `The server said ${res.status}`);
    error.status = res.status;
    throw error;
  }
  return data;
}

function Chips({ label, options, value, onPick, show = (x) => x }) {
  return (
    <div className="group">
      <span>{label}</span>
      {options.map((o) => (
        <button key={o} className={o === value ? "chip on" : "chip"} onClick={() => onPick(o)}>
          {show(o)}
        </button>
      ))}
    </div>
  );
}

function Player({ story }) {
  return (
    <section className="player">
      <h2>{story.title}</h2>
      <p className="meta">
        {story.status === "approved" ? "Checked and approved" : "A favourite safe story"} ·{" "}
        {story.minutes} min · {story.music_mood} sounds
      </p>
      <audio controls autoPlay src={`${API}${story.audio_url}`} />
    </section>
  );
}

function AuthScreen({ onLoggedIn }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    setError("");
    if (mode === "signup" && password.length < 8) return setError("Password needs at least 8 characters.");
    if (mode === "signup" && !agree) return setError("Please accept the privacy notice to continue.");
    setBusy(true);
    try {
      const data =
        mode === "signup"
          ? await call("/auth/signup", { body: { email, password, accept_privacy: true } })
          : await call("/auth/login", { body: { email, password } });
      onLoggedIn(data.token, data.parent);
    } catch (err) {
      setError(err.status ? err.message : "Can't reach the API. Is it running?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="page">
      <h1>Sleepy Time Stories</h1>
      <p className="sub">Calm bedtime stories that learn what helps your child sleep.</p>

      <div className="tabs">
        <button className={mode === "login" ? "tab on" : "tab"} onClick={() => setMode("login")}>Log in</button>
        <button className={mode === "signup" ? "tab on" : "tab"} onClick={() => setMode("signup")}>Sign up</button>
      </div>

      <form className="auth" onSubmit={submit}>
        <label className="field">
          Email
          <input className="input" type="email" required autoComplete="email"
            value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          Password
          <input className="input" type="password" required
            autoComplete={mode === "signup" ? "new-password" : "current-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>

        {mode === "signup" && (
          <label className="consent">
            <input type="checkbox" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
            <span>
              I am the parent or guardian. I agree to the privacy notice: Sleepy Time Stories stores my
              email and my child's story choices (age group, hero, place, sleep feedback), never my
              child's name. I can delete everything at any time.
            </span>
          </label>
        )}

        <button className="start" disabled={busy}>
          {busy ? "Please wait…" : mode === "signup" ? "Create account" : "Log in"}
        </button>
        {error && <p className="error">{error}</p>}
      </form>
    </main>
  );
}

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("token"));
  const [me, setMe] = useState(null);

  const [tab, setTab] = useState("plan");
  const [ageBand, setAgeBand] = useState("5-6");
  const [hero, setHero] = useState("owl");
  const [place, setPlace] = useState("forest");
  const [minutes, setMinutes] = useState(10);
  const [goal, setGoal] = useState("own_room");

  const [plan, setPlan] = useState(null);
  const [story, setStory] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const [showDelete, setShowDelete] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");

  // After login (or a page refresh): who am I, and load my newest plan.
  useEffect(() => {
    localStorage.removeItem("planId"); // the old version kept this; plans now live in your account
    if (!token) return;
    let cancelled = false;
    (async () => {
      try {
        const who = await call("/me", { token });
        const list = await call("/plans", { token });
        const latest = list.length ? await call(`/plans/${list[0].id}`, { token }) : null;
        if (!cancelled) {
          setMe(who);
          setPlan(latest);
        }
      } catch (e) {
        if (e.status === 401 && !cancelled) {
          localStorage.removeItem("token"); // token expired: back to the login screen
          setToken(null);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  function logout() {
    localStorage.removeItem("token");
    setToken(null);
    setMe(null);
    setPlan(null);
    setStory(null);
    setShowDelete(false);
    setDeletePassword("");
  }

  if (!token) {
    return (
      <AuthScreen
        onLoggedIn={(newToken, parent) => {
          localStorage.setItem("token", newToken);
          setMe(parent);
          setToken(newToken);
        }}
      />
    );
  }

  const api = (path, options = {}) => call(path, { ...options, token });

  async function run(message, job) {
    setBusy(message);
    setError("");
    try {
      await job();
    } catch (e) {
      if (e.status === 401) logout();
      else setError(e.status ? e.message : "Can't reach the API. Is it running?");
    } finally {
      setBusy("");
    }
  }

  const choices = { age_band: ageBand, hero, place, minutes };
  const tonight = plan?.nights.find((n) => !n.outcome);

  const makeStory = () =>
    run("Writing and checking your story… this can take a few minutes", async () => {
      setStory(await api("/stories", { body: choices }));
    });

  const makePlan = () =>
    run("Planning your week…", async () => {
      setPlan(await api("/plans", { body: { ...choices, goal } }));
      setStory(null);
    });

  const playTonight = () =>
    run(`Writing night ${tonight.night}'s story… this can take a few minutes`, async () => {
      setStory(await api(`/plans/${plan.id}/nights/${tonight.night}/story`, { body: {} }));
    });

  const sendFeedback = (outcome) =>
    run("Saving…", async () => {
      setPlan(await api(`/plans/${plan.id}/feedback`, { body: { night: tonight.night, outcome } }));
      setStory(null);
    });

  const newPlan = () => {
    setPlan(null); // the old plan stays saved in your account
    setStory(null);
  };

  const deleteAccount = () =>
    run("Deleting your account…", async () => {
      await api("/me", { method: "DELETE", body: { password: deletePassword } });
      logout();
    });

  return (
    <main className="page">
      <header className="top">
        <h1>Sleepy Time Stories</h1>
        <div className="who">
          {me?.email} · <button className="link" onClick={logout}>Log out</button>
        </div>
      </header>

      <div className="tabs">
        <button className={tab === "plan" ? "tab on" : "tab"} onClick={() => setTab("plan")}>Weekly plan</button>
        <button className={tab === "story" ? "tab on" : "tab"} onClick={() => setTab("story")}>Tonight's story</button>
      </div>

      {(tab === "story" || !plan) && (
        <>
          <label>Age
            <select value={ageBand} onChange={(e) => setAgeBand(e.target.value)}>
              <option>3-4</option><option>5-6</option><option>7-8</option>
            </select>
          </label>
          <Chips label="Hero" options={HEROES} value={hero} onPick={setHero} />
          <Chips label="Place" options={PLACES} value={place} onPick={setPlace} show={(p) => p.replace("_", " ")} />
          <Chips label="Length" options={MINUTES} value={minutes} onPick={setMinutes} show={(m) => `${m} min`} />
        </>
      )}

      {tab === "story" && (
        <button className="start" onClick={makeStory} disabled={!!busy}>Make my story</button>
      )}

      {tab === "plan" && !plan && (
        <>
          <Chips label="Goal" options={Object.keys(GOALS)} value={goal} onPick={setGoal} show={(g) => GOALS[g]} />
          <button className="start" onClick={makePlan} disabled={!!busy}>Plan our week</button>
        </>
      )}

      {tab === "plan" && plan && (
        <section className="plan">
          <h2>{plan.title}</h2>
          <p className="note">{plan.agent_note}</p>
          <ol className="nights">
            {plan.nights.map((n) => (
              <li key={n.night} className={n.night === tonight?.night ? "tonight" : ""}>
                <strong>Night {n.night}</strong> · {n.minutes} min
                {n.outcome && <em> · {n.outcome === "fell_asleep" ? "fell asleep" : "still awake"}</em>}
                <div className="beat">{n.beat}</div>
              </li>
            ))}
          </ol>

          {tonight ? (
            <>
              <button className="start" onClick={playTonight} disabled={!!busy}>
                Play night {tonight.night}'s story
              </button>
              <p className="ask">How did night {tonight.night} go?</p>
              <div className="feedback">
                <button className="chip" onClick={() => sendFeedback("fell_asleep")} disabled={!!busy}>Fell asleep</button>
                <button className="chip" onClick={() => sendFeedback("still_awake")} disabled={!!busy}>Still awake</button>
              </div>
            </>
          ) : (
            <p className="note">The week is complete.</p>
          )}
          <button className="link" onClick={newPlan}>Start a new plan</button>
        </section>
      )}

      {busy && <p className="busy">{busy}</p>}
      {error && <p className="error">{error}</p>}
      {story && <Player story={story} />}

      <section className="account">
        {!showDelete ? (
          <button className="link" onClick={() => setShowDelete(true)}>Delete my account</button>
        ) : (
          <>
            <p className="warn">
              This deletes your account, all your plans and all feedback. It can't be undone.
            </p>
            <input className="input" type="password" placeholder="Type your password to confirm"
              value={deletePassword} onChange={(e) => setDeletePassword(e.target.value)} />
            <div className="feedback">
              <button className="danger" onClick={deleteAccount} disabled={!deletePassword || !!busy}>
                Delete everything
              </button>
              <button className="chip" onClick={() => { setShowDelete(false); setDeletePassword(""); }}>
                Cancel
              </button>
            </div>
          </>
        )}
      </section>
    </main>
  );
}