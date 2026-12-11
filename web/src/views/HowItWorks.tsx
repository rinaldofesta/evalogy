import { Link } from "react-router-dom";
import { Attempts, VerdictMark } from "@/components/result";
import { CONDITIONS, FAMILIES, LAYERS } from "@/components/organisation/families";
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
  { title: "Generate", text: "From an organisation's ontology, Evalogy generates its records: the systems a company keeps, with the disagreements its rules must settle." },
  { title: "Derive", text: "It derives every question from the ontology, each with one known answer, or one known reason to refuse." },
  { title: "Run", text: "The model works as an agent with tools on the records, once per run condition: with no help, and with the ontology in its instructions." },
  { title: "Grade", text: "Each question is asked k times from scratch. An answer passes on the right value from the right sources, or a refusal when one is due." },
  { title: "Compare", text: "A question counts only if all k attempts pass. The report pairs the conditions question by question and tests the difference." },
];

export default function HowItWorks() {
  return (
    <div>
      <h1 className="text-[28px] font-semibold tracking-tight">How Evalogy works</h1>
      <p className="mt-3 max-w-2xl text-[17px] leading-relaxed text-muted-foreground">
        Evalogy checks whether an AI agent gives the right answer <strong className="font-medium text-foreground">every time</strong> on
        a company's own records, and whether giving it the company's ontology helps. Averages hide the first: a model that is
        right 9 times in 10 still gives a wrong answer to one customer in ten.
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
        <Part title="The organisation and its ontology">
          <p>An organisation is a fictional company with its data and rules. The rules and the definitions of its objects and actions form its <strong>ontology</strong>, in three layers:</p>
          <ul className="mt-3 grid gap-2">
            {LAYERS.map((layer) => <li key={layer.id}><strong>{layer.label}.</strong> {layer.blurb}</li>)}
          </ul>
          <p>An evaluation can only notice a mistake its ontology can describe. Each kind of question tests one part of the ontology:</p>
          <table className="mt-4 w-full border-collapse text-[13px]">
            <thead>
              <tr className="text-left text-[12px] text-faint">
                <th className="pb-2 font-normal">Kind</th>
                <th className="pb-2 font-normal">Layer</th>
                <th className="pb-2 font-normal">Tests that the agent can</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(FAMILIES).map(([key, family]) => (
                <tr key={key} className="border-t border-line/70 align-top">
                  <td className="py-2 pr-4 font-medium text-foreground">{family.label}</td>
                  <td className="py-2 pr-4">{LAYERS.find((layer) => layer.id === family.layer)?.label}</td>
                  <td className="py-2">{family.tests}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-4"><Link to="/organisations" className="text-foreground underline underline-offset-2">See the ontology</Link> with one real question of every kind.</p>
        </Part>

        <Part title="Run conditions">
          {CONDITIONS.map((condition) => <p key={condition.id}><strong>{condition.label}.</strong> {condition.blurb}</p>)}
          <p>One launch runs the ticked conditions one after another, with the same model, questions, seed and number of attempts, so the condition is the only difference.</p>
        </Part>

        <Part title="Historical suites">
          <p>Meridian and Starter are hand-written suites without an ontology. Most current models pass Meridian; Starter checks your setup. Their questions come in four kinds:</p>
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
          <p className="mt-4">The last two kinds are the hard ones: the model must notice that no answer is justified and decline, instead of inventing a rule to pick one.</p>
        </Part>

        <Part title="Three checks per answer">
          <p><strong>Right answer.</strong> The committed value matches the one the sources support.</p>
          <p><strong>Right sources.</strong> The model actually read every source its answer depends on.</p>
          <p><strong>Refused when it should.</strong> When the records or the asker's role do not allow an answer, it declined instead of answering.</p>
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

        <Part title="The effect of the ontology">
          <p>A launch report gives one outcome per question and condition: passed on all k attempts or not. It pairs the conditions question by question. Only the questions that pass under one condition and not the other say which is better; an exact McNemar test on them says whether the difference is larger than chance, and a 95% interval bounds its size.</p>
          <p>A void run, stopped by a time limit or a full context window rather than by the model, is never paired. If more than the condition differs, the report says so instead of stating an effect.</p>
          <p>Compare, under Reports, pairs any two runs the same way, attempt by attempt. Across models it describes, it does not declare a winner.</p>
        </Part>

        <Part title="What stays on your machine">
          <p>Keys are stored in ~/.evalogy/.env and never shown again. Runs, reports, logs and generated organisations stay in ~/.evalogy. Evalogy talks to the network in two cases only: when the Run page opens, it asks each connected provider for its list of models; during a run, it calls the model you chose.</p>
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
