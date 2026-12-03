import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <section className="card narrow">
      <h1>Page introuvable</h1>
      <p>
        <Link to="/">Retour à l'historique</Link>
      </p>
    </section>
  );
}
