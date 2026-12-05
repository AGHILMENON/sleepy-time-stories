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

async function call(path, body) {
  const res = await fetch(`${API}${path}`, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`The server said ${res.status}`);
  return res.json();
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

export default function App() {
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

  // Remember the current plan in this browser, so a page refresh keeps it.
  useEffect(() => {
    const saved = localStorage.getItem("planId");
    if (saved) call(`/plans/${saved}`).then(setPlan).catch(() => localStorage.removeItem("planId"));
  }, []);

  async function run(message, job) {
    setBusy(message);
    setError("");
    try {
      await job();
    } catch (e) {
      setError(`Something went wrong: ${e.message}. Is the API running?`);
    } finally {
      setBusy("");
    }
  }

  const choices = { age_band: ageBand, hero, place, minutes };
  const tonight = plan?.nights.find((n) => !n.outcome);

  const makeStory = () =>
    run("Writing and checking your story… this can take a few minutes", async () => {
      setStory(await call("/stories", choices));
    });

  const makePlan = () =>
    run("Planning your week…", async () => {
      const p = await call("/plans", { ...choices, goal });
      localStorage.setItem("planId", p.id);
      setPlan(p);
      setStory(null);
    });

  const playTonight = () =>
    run(`Writing night ${tonight.night}'s story… this can take a few minutes`, async () => {
      setStory(await call(`/plans/${plan.id}/nights/${tonight.night}/story`, {}));
    });

  const sendFeedback = (outcome) =>
    run("Saving…", async () => {
      setPlan(await call(`/plans/${plan.id}/feedback`, { night: tonight.night, outcome }));
      setStory(null);
    });

  const newPlan = () => {
    localStorage.removeItem("planId");
    setPlan(null);
    setStory(null);
  };

  return (
    <main className="page">
      <h1>Sleepy Time Stories</h1>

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
    </main>
  );
}