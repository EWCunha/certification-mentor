import ExamApp from "../components/exam-app";

export default function Page() {
  const publishableKey =
    process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY ||
    process.env.CLERK_PUBLISHABLE_KEY ||
    "";
  return <ExamApp publishableKey={publishableKey} />;
}
