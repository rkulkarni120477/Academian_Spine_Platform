import Link from "next/link";

export default function NotFound() {
  return (
    <section>
      <h1>Page not found</h1>
      <p>The page you asked for does not exist.</p>
      <Link href="/">Go to spines</Link>
    </section>
  );
}
