"use client";

import { useEffect, useRef, useState } from "react";
import {
  ClerkProvider,
  SignIn,
  useAuth,
  useClerk,
  useUser,
} from "@clerk/react";
import {
  CheckoutProvider,
  PaymentElement,
  PaymentElementProvider,
  useCheckout,
  usePaymentElement,
  usePaymentMethods,
  usePlans,
  useSubscription,
} from "@clerk/react/experimental";

export default function ExamApp({ publishableKey }) {
  const key = publishableKey || process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
  if (!key) {
    return (
      <main>
        <h1>Certification mentor</h1>
        <p className="error">Set CLERK_PUBLISHABLE_KEY.</p>
      </main>
    );
  }
  return (
    <ClerkProvider
      publishableKey={key}
      appearance={{
        variables: {
          colorPrimary: "#1d4ed8",
          colorBackground: "#ffffff",
          borderRadius: "0.9rem",
          fontFamily: "inherit",
        },
      }}
    >
      <Exam />
    </ClerkProvider>
  );
}

function Exam() {
  const { isLoaded, isSignedIn, user } = useUser();
  const { getToken } = useAuth();
  const { signOut } = useClerk();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [exam, setExam] = useState(null);
  const [cardOpen, setCardOpen] = useState(false);
  const userId = user ? user.id : "";
  const billing = useBillingStatus(isSignedIn);
  const openedFor = useRef("");

  useEffect(() => {
    if (!isSignedIn || !userId || billing.loading || billing.accountSet) {
      return;
    }
    if (openedFor.current === userId) {
      return;
    }
    openedFor.current = userId;
    setCardOpen(true);
  }, [isSignedIn, userId, billing.loading, billing.accountSet]);

  async function run(path, body) {
    setError("");
    setBusy(path);
    try {
      const next = await request(path, getToken, body);
      setExam(next);
      if ((next.messages || []).some(isFreeLimit)) {
        setCardOpen(true);
      }
    } catch (err) {
      setError(err.message);
      if (isFreeLimit(err.message)) {
        setCardOpen(true);
      }
    } finally {
      setBusy("");
    }
  }

  if (!isLoaded) {
    return (
      <div className="shell">
        <Topbar />
        <main className="stage">
          <p className="muted">Loading…</p>
        </main>
      </div>
    );
  }

  if (!isSignedIn || !user) {
    return (
      <div className="shell gate">
        <Topbar />
        <main className="stage">
          <section className="intro">
            <p className="eyebrow">CCAR-F</p>
            <h1>Practice the exam the way it is given.</h1>
            <p className="lede">
              Sign in, then work through one question at a time. Each answer is checked before the next question appears.
            </p>
            {error ? <p className="error">{error}</p> : null}
          </section>
          <div className="sign-in">
            <SignIn routing="hash" />
          </div>
        </main>
      </div>
    );
  }

  const google = (user.externalAccounts || []).find((item) =>
    String(item.provider || "").includes("google")
  );
  const question = exam && !exam.ended ? exam.question : null;
  const overall = exam && exam.stats && exam.stats.overall;
  const freeLimited =
    isFreeLimit(error) || (exam && exam.messages && exam.messages.some(isFreeLimit));

  return (
    <div className="shell">
      <Topbar>
        <button
          className="profile"
          type="button"
          aria-label="Account"
          aria-expanded={cardOpen}
          onClick={() => setCardOpen((open) => !open)}
        >
          <img src={user.imageUrl} alt="" />
        </button>
      </Topbar>
      {cardOpen ? (
        <button
          className="backdrop"
          type="button"
          aria-label="Close account"
          onClick={() => setCardOpen(false)}
        />
      ) : null}
      <aside className={cardOpen ? "account-card open" : "account-card"}>
        <button className="close" type="button" onClick={() => setCardOpen(false)}>
          Close
        </button>
        <div className="card-person">
          <img src={user.imageUrl} alt="" />
          <div>
            <p className="person-name">{user.fullName || "Account"}</p>
            <p className="muted">
              {user.primaryEmailAddress ? user.primaryEmailAddress.emailAddress : ""}
            </p>
            {google ? <p className="muted">Signed in with Google</p> : null}
          </div>
        </div>
        <h2>
          {billing.loading
            ? "Checking your account"
            : billing.accountSet
              ? "Account set"
              : "Register your account"}
        </h2>
        <p className="muted">
          {billing.accountSet
            ? "This account has a credit card and a completed payment."
            : "Pay for the regular plan. Clerk collects the card."}
        </p>
        <div className="status-list">
          <div>
            <span>Credit card</span>
            <span className={billing.cardOnFile ? "pill ok" : "pill"}>
              {billing.cardOnFile ? "Registered" : "Not registered"}
            </span>
          </div>
          <div>
            <span>Payment</span>
            <span className={billing.paid ? "pill ok" : "pill"}>
              {billing.paid ? "Paid" : "Not paid"}
            </span>
          </div>
        </div>
        {billing.error ? <p className="error">{clerkMessage(billing.error)}</p> : null}
        {!billing.loading && !billing.accountSet ? (
          <RegularCheckout onPaid={() => billing.revalidate()} />
        ) : null}
        <button className="secondary" type="button" onClick={() => signOut()}>
          Sign out
        </button>
      </aside>
      <main className="stage">
        <section className="panel">
          <p className="eyebrow">CCAR-F practice exam</p>
          <h1>Certification mentor</h1>
          {error ? <p className="error">{error}</p> : null}
          {exam && exam.feedback && exam.feedback.correct === false ? (
            <div className="feedback">
              <p className="feedback-title">Incorrect</p>
              <p>{"Correct answer is: " + exam.feedback.correct_answer + "."}</p>
              {exam.feedback.reason ? <p>{exam.feedback.reason}</p> : null}
            </div>
          ) : null}
          {exam && exam.messages && exam.messages.length ? (
            <div className="messages">{exam.messages.join("\n\n")}</div>
          ) : null}
          {overall ? (
            <p className="stats">
              {"Score: " + overall.correct + " / " + overall.total}
            </p>
          ) : null}
          {question && !freeLimited ? (
            <AnswerForm
              key={question.number}
              question={question}
              busy={busy}
              onSubmit={(letter) =>
                run("/exam/answer", { session_id: exam.session_id, letter })
              }
              onEnd={() => run("/exam/end", { session_id: exam.session_id })}
            />
          ) : (
            <div className="start-block">
              {freeLimited ? (
                <p className="lede">
                  The free plan includes 5 questions. Subscribe to regular in the account panel to continue.
                </p>
              ) : (
                <>
                  <p className="lede">
                    {exam && exam.ended
                      ? "This exam is finished."
                      : "Start when you are ready. The first question can take about a minute."}
                  </p>
                  <button type="button" disabled={!!busy} onClick={() => run("/exam/start")}>
                    {busy ? (
                      <>
                        <Spinner /> Starting…
                      </>
                    ) : (
                      "Start exam"
                    )}
                  </button>
                </>
              )}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

function isFreeLimit(text) {
  return String(text || "").includes("free plan includes 5 questions");
}

function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}

function Topbar({ children }) {
  return (
    <header className="topbar">
      <div className="brand">
        <span className="mark" aria-hidden="true">
          CM
        </span>
        <span>Certification mentor</span>
      </div>
      {children}
    </header>
  );
}

const PLAN_KEY = "regular";

function priceKey(price) {
  return String(price.key || price.slug || "").toLowerCase();
}

function useBillingStatus(enabled) {
  const subscription = useSubscription({ for: "user", enabled });
  const methods = usePaymentMethods({ for: "user", enabled });
  const items =
    subscription.data && subscription.data.subscriptionItems
      ? subscription.data.subscriptionItems
      : [];
  const paid = items.some((item) => item.status === "active" && itemIsRegular(item));
  const cardOnFile = (methods.data || []).some((method) => method.status === "active");
  return {
    loading: Boolean(enabled) && (subscription.isLoading || methods.isLoading),
    cardOnFile,
    paid,
    accountSet: cardOnFile && paid,
    error: subscription.error || methods.error,
    revalidate: () => Promise.all([subscription.revalidate(), methods.revalidate()]),
  };
}

function itemIsRegular(item) {
  const plan = item.plan || {};
  if (String(plan.slug || "").toLowerCase() === PLAN_KEY) {
    return true;
  }
  return (plan.availablePrices || []).some(
    (price) => price.id === item.priceId && priceKey(price) === PLAN_KEY
  );
}

function RegularCheckout({ onPaid }) {
  const plans = usePlans({ for: "user" });
  const list = plans.data || [];
  let plan = list.find((item) => String(item.slug || "").toLowerCase() === PLAN_KEY);
  let price = null;
  if (!plan) {
    for (const item of list) {
      const match = (item.availablePrices || []).find((entry) => priceKey(entry) === PLAN_KEY);
      if (match) {
        plan = item;
        price = match;
        break;
      }
    }
  } else {
    price = (plan.availablePrices || []).find((entry) => priceKey(entry) === PLAN_KEY) || null;
  }

  if (plans.isLoading) {
    return <p>Loading the regular plan…</p>;
  }
  if (plans.error) {
    return <p className="error">{clerkMessage(plans.error)}</p>;
  }
  if (!plan) {
    const keys = list.map((item) => item.slug).filter(Boolean).join(", ");
    return (
      <p className="error">
        {keys
          ? `The regular price is not available. Visible plans: ${keys}.`
          : "The regular price is not available."}
      </p>
    );
  }

  const monthly = price ? price.fee : plan.fee;
  return (
    <CheckoutProvider
      for="user"
      planId={plan.id}
      planPeriod={monthly ? "month" : "annual"}
      {...(price ? { priceId: price.id } : {})}
    >
      <CheckoutForm planName={plan.name} onPaid={onPaid} />
    </CheckoutProvider>
  );
}

function clerkMessage(error) {
  const first = error && error.errors && error.errors[0];
  return (
    (first && (first.longMessage || first.message)) ||
    (error && (error.longMessage || error.message)) ||
    "Clerk billing is unavailable."
  );
}

function CheckoutForm({ planName, onPaid }) {
  const { checkout } = useCheckout();
  const [startError, setStartError] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current || checkout.status !== "needs_initialization") {
      return;
    }
    started.current = true;
    checkout.start().then((result) => {
      if (result.error) {
        started.current = false;
        setStartError(clerkMessage(result.error));
      }
    });
  }, [checkout]);

  if (startError) {
    return <p className="error">{startError}</p>;
  }
  if (checkout.status !== "needs_confirmation" && checkout.status !== "completed") {
    return <p>Preparing checkout for {planName}…</p>;
  }

  return (
    <PaymentElementProvider checkout={checkout}>
      <CardForm onPaid={onPaid} />
    </PaymentElementProvider>
  );
}

function CardForm({ onPaid }) {
  const { checkout, fetchStatus } = useCheckout();
  const { submit, isFormReady } = usePaymentElement();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    if (!isFormReady || submitting) {
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const submitted = await submit();
      if (submitted.error || !submitted.data) {
        setError(
          (submitted.error && submitted.error.error && submitted.error.error.message) ||
            "Check the card details."
        );
        return;
      }
      const confirmed = await checkout.confirm({
        paymentToken: submitted.data.paymentToken,
        gateway: submitted.data.gateway,
      });
      if (confirmed.error) {
        setError(confirmed.error.message || "Payment was not confirmed.");
        return;
      }
      const finished = await checkout.finalize();
      if (finished.error) {
        setError(finished.error.message || "Payment was not completed.");
        return;
      }
      await onPaid();
    } catch (err) {
      setError(err.message || "Payment failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      <PaymentElement fallback={<p>Loading the card form…</p>} />
      {error ? <p className="error">{error}</p> : null}
      <button
        type="submit"
        disabled={!isFormReady || submitting || fetchStatus === "fetching"}
      >
        {submitting ? (
          <>
            <Spinner /> Paying…
          </>
        ) : (
          "Pay"
        )}
      </button>
    </form>
  );
}

function AnswerForm({ question, busy, onSubmit, onEnd }) {
  const [letter, setLetter] = useState("");
  const [localError, setLocalError] = useState("");

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (!letter) {
          setLocalError("Choose a letter.");
          return;
        }
        setLocalError("");
        onSubmit(letter);
      }}
    >
      <p className="q-label">Question {question.number}</p>
      <p id="stem" className="stem">
        {question.stem}
      </p>
      <fieldset aria-labelledby="stem">
        {question.choices.map((choice) => (
          <label key={choice.letter} className={letter === choice.letter ? "choice selected" : "choice"}>
            <input
              type="radio"
              name="letter"
              value={choice.letter}
              checked={letter === choice.letter}
              onChange={() => setLetter(choice.letter)}
            />
            <span className="letter">{choice.letter}</span>
            <span>{choice.text}</span>
          </label>
        ))}
      </fieldset>
      {localError ? <p className="error">{localError}</p> : null}
      <div className="actions">
        <button type="submit" disabled={!!busy}>
          {busy === "/exam/answer" ? (
            <>
              <Spinner /> Checking…
            </>
          ) : (
            "Submit"
          )}
        </button>
        <button className="secondary" type="button" disabled={!!busy} onClick={onEnd}>
          {busy === "/exam/end" ? (
            <>
              <Spinner /> Ending…
            </>
          ) : (
            "End exam"
          )}
        </button>
      </div>
    </form>
  );
}

async function request(path, getToken, body) {
  const token = await getToken();
  if (!token) {
    throw new Error("Sign in to continue.");
  }
  const response = await fetch(path, {
    method: "POST",
    headers: {
      Authorization: "Bearer " + token,
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload.detail;
    throw new Error(typeof detail === "string" ? detail : response.statusText);
  }
  return payload;
}
