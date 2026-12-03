import { Link } from "react-router-dom";
import { PageTitle } from "../components/ui";
export function Documentation() {
  return (
    <main className="public-page">
      <PageTitle
        eyebrow="Documentation"
        title="How SignAI works"
        detail="A concise guide to the current interface and its boundaries."
      />
      <div className="grid grid-2">
        <article className="card">
          <h2>Pipeline</h2>
          <p>
            When you explicitly start recognition, the browser uses its
            configured hand-landmark detector. Compact normalized landmark
            coordinates and handedness can be sent to the configured recognition
            service. You review the observed sequence before requesting sentence
            refinement or speech.
          </p>
        </article>
        <article className="card">
          <h2>Privacy</h2>
          <p>
            Camera frames stay in the browser. SignAI sends landmark coordinates
            for recognition rather than camera images. Saved sessions are
            created only when you choose to save them.
          </p>
        </article>
        <article className="card">
          <h2>Limitations</h2>
          <p>
            This is a limited-vocabulary interface for supported isolated
            gestures. It is not a universal sign-language translator, does not
            infer intent, and does not manufacture predictions when a model is
            unavailable.
          </p>
        </article>
        <article className="card">
          <h2>Activation and configuration</h2>
          <p>
            Recognition, refinement, and speech depend on the services and model
            configured for your deployment. Check{" "}
            <Link className="link" to="/status">
              System status
            </Link>{" "}
            for live availability. Configure language and preferences in{" "}
            <Link className="link" to="/settings">
              Settings
            </Link>
            .
          </p>
        </article>
      </div>
      <section className="card" style={{ marginTop: 18 }}>
        <h2>Project documentation</h2>
        <p>
          The project’s source and deployment documentation are maintained with
          the SignAI project. This page intentionally does not claim a public
          repository or support channel unless one is configured for this
          deployment.
        </p>
        <Link className="button button-secondary" to="/">
          Return home
        </Link>
      </section>
    </main>
  );
}
