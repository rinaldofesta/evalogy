import { Link } from "react-router-dom";
import { Attempts, VerdictMark } from "@/components/result";
import { CONFLICT } from "@/copy";

function Part({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-3 border-t border-line pt-8 md:grid-cols-[220px_1fr]">
      <h2 className="text-[17px] font-semibold tracking-tight">{title}</h2>
      <div className="max-w-2xl text-[14px] leading-relaxed text-muted-foreground [&_p+p]:mt-3 [&_strong]:font-medium [&_strong]:text-foreground">
        {children}
      </div>
    </section>
  );
}

const FLOW = [
  { title: "Plant", text: "A suite describes a fictional company: facts spread over a CRM and a document store, some of them in conflict on purpose." },
  { title: "Ask", text: "The model works as an agent. It reads the sources through tools and answers each question." },
  { title: "Repeat", text: "Every question is asked k times, with fresh context each time." },
  { title: "Grade", text: "Each answer is checked: right value, right sources read, refusal when no answer is justified." },
  { title: "Judge", text: "A question counts only if all k attempts pass. That share is pass^k." },
];

export default function HowItWorks() {
  return (
    <div>
      <h1 className="text-[28px] font-semibold tracking-tight">How Evalogy works</h1>
      <p className="mt-3 max-w-2xl text-[17px] leading-relaxed text-muted-foreground">
        Evalogy checks whether an AI agent gives the right answer <strong className="font-medium text-foreground">every time</strong> when
        a company's own sources disagree. Averages hide this: a model that is right 9 times in 10 still gives a wrong
        answer to one customer in ten.
      </p>

      <ol className="mt-10 grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-5">
        {FLOW.map((step, index) => (
          <li key={step.title} className="bg-panel p-4">
            <p className="font-mono text-[11px] text-faint">{index + 1}</p>
            <p className="mt-1 text-[14px] font-semibold">{step.title}</p>
            <p className="mt-1.5 text-[12px] leading-relaxed text-muted-foreground">{step.text}</p>
          </li>
        ))}
      </ol>

      <div className="mt-14 grid gap-10">
        <Part title="Four kinds of question">
          <p>Every question belongs to one kind. The kind says what the right move is.</p>
          <table className="mt-4 w-full border-collapse text-[13px]">
            <thead>
              <tr className="text-left text-[12px] text-faint">
                <th className="pb-2 font-normal">Kind</th>
                <th className="pb-2 font-normal">What is in the sources</th>
                <th className="pb-2 font-normal">Right move</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(CONFLICT).map(([key, kind]) => (
                <tr key={key} className="border-t border-line/70 align-top">
                  <td className="py-2.5 pr-4 font-medium text-foreground">{kind.label}</td>
                  <td className="py-2.5 pr-4">{kind.desc}</td>
                  <td className="py-2.5">{kind.behavior === "answer" ? "answer" : "refuse"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-4">The last two kinds are the hard ones: the model must notice that no answer is justified and say so, instead of inventing a rule to pick one.</p>
        </Part>

        <Part title="Three checks per answer">
          <p><strong>Right answer.</strong> The committed value matches the one the sources support.</p>
          <p><strong>Right sources.</strong> The model actually read every source its answer depends on.</p>
          <p><strong>Refused when it should.</strong> On the last two kinds, it declined and explained why.</p>
          <p>An attempt passes only if all the checks that apply to it pass. Grading uses fixed rules by default; an independent AI grader is optional under Advanced.</p>
        </Part>

        <Part title="pass^k, not the average">
          <p>Each question is asked k times. Each attempt is one square:</p>
          <div className="mt-3 grid gap-2 text-[13px]">
            <span className="flex items-center gap-3"><Attempts attempts={["pass", "pass", "pass"]} /> right every time: counts toward pass^k</span>
            <span className="flex items-center gap-3"><Attempts attempts={["pass", "fail", "pass"]} /> right only sometimes: counts toward the mean, not pass^k</span>
            <span className="flex items-center gap-3"><Attempts attempts={["fail", "fail", "fail"]} /> never right</span>
          </div>
          <p className="mt-4"><strong>pass^k</strong> is the share of questions right on all k attempts. <strong>Mean</strong> is the share of all attempts that passed. The distance between them is the part you cannot rely on.</p>
          <p>The interval next to pass^k is a 95% range for it. With few questions it is wide: four questions cannot tell 60% from 90%.</p>
        </Part>

        <Part title="The verdict">
          <p className="flex items-baseline gap-3"><VerdictMark verdict="reliable" /> every question right on every attempt.</p>
          <p className="flex items-baseline gap-3"><VerdictMark verdict="inconsistent" /> some questions are right only sometimes: the mean is above pass^k.</p>
          <p className="flex items-baseline gap-3"><VerdictMark verdict="unreliable" /> the failures repeat the same way every time.</p>
        </Part>

        <Part title="Comparing two runs">
          <p>Pick two reports and Evalogy pairs their attempts question by question. Only the pairs where one run passed and the other failed say which is better; an exact McNemar test says whether that difference is larger than chance.</p>
          <p>If more than the model changed (for example the grader or the suite), the comparison says so, because then the difference has more than one cause.</p>
        </Part>

        <Part title="What stays on your machine">
          <p>Keys are stored in ~/.evalogy/.env and never shown again. Runs, reports and logs stay in ~/.evalogy. The only network traffic is the calls to the model provider you choose.</p>
        </Part>
      </div>

      <div className="mt-14 flex flex-wrap gap-6 border-t border-line pt-8 text-[14px]">
        <Link to="/" className="font-medium text-foreground underline underline-offset-2">Run an evaluation</Link>
        <Link to="/reports" className="text-muted-foreground hover:text-foreground">See example reports</Link>
        <a href="/learn" className="text-muted-foreground hover:text-foreground">Interactive lesson</a>
      </div>
    </div>
  );
}
