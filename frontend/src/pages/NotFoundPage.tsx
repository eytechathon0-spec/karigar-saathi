import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-2xl font-bold">Page not found</h1>
      <Link to="/" className="min-h-12 rounded-xl bg-navy-800 px-5 py-3 font-semibold text-cream-50">
        Go to home
      </Link>
    </main>
  );
}
