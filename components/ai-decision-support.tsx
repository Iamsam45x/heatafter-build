"use client";

import { useState } from "react";
import type { FormEvent, KeyboardEvent } from "react";
import { Activity, ArrowRight, CircleHelp, FileText, MessageCircle, Send, Sparkles } from "lucide-react";
import type { AiDecisionContext, AiDecisionRequest, AiIncidentInterpretation } from "@/lib/ai-decision-support";

type Props = {
  context: AiDecisionContext;
  onScenarioChange: (tempDelta: number, failedNodeIds: string[]) => void;
};

type ApiResponse = {
  error?: string;
  text?: string;
  interpretation?: AiIncidentInterpretation;
};

export function AiDecisionSupport({ context, onScenarioChange }: Props) {
  const [incident, setIncident] = useState("");
  const [question, setQuestion] = useState("");
  const [interpretation, setInterpretation] = useState<AiIncidentInterpretation | null>(null);
  const [report, setReport] = useState<{ title: string; text: string } | null>(null);
  const [busyAction, setBusyAction] = useState<AiDecisionRequest["action"] | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function requestSupport(payload: AiDecisionRequest) {
    setBusyAction(payload.action);
    setError("");
    setNotice("");
    try {
      const response = await fetch("/api/ai/decision-support", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const result = await response.json() as ApiResponse;
      if (!response.ok) throw new Error(result.error ?? "AI decision support could not complete this request.");
      return result;
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "AI decision support could not complete this request.");
      return null;
    } finally {
      setBusyAction(null);
    }
  }

  async function interpretIncident() {
    const result = await requestSupport({ action: "interpret", incident: incident.trim(), context });
    if (result?.interpretation) setInterpretation(result.interpretation);
  }

  async function generateReport(action: "explain" | "brief") {
    const result = await requestSupport({ action, context });
    if (result?.text) setReport({ title: action === "explain" ? "Cascade explanation" : "Emergency situation brief", text: result.text });
  }

  async function askQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submittedQuestion = question.trim();
    if (!submittedQuestion) return;
    const result = await requestSupport({ action: "answer", question: submittedQuestion, context });
    if (result?.text) {
      setReport({ title: "Scenario answer", text: result.text });
      setQuestion("");
    }
  }

  function handleQuestionKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey) return;
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  function applyInterpretation() {
    if (!interpretation) return;
    onScenarioChange(interpretation.tempDelta, interpretation.failedNodeIds);
    setNotice("Scenario inputs applied. The deterministic simulation will recalculate the impacts.");
    setInterpretation(null);
  }

  const hasSimulation = context.simulation !== null;
  const isBusy = busyAction !== null;

  return (
    <section id="ai-support" className="panel ai-support-panel" aria-labelledby="ai-support-title" aria-busy={isBusy}>
      <div className="ai-support-heading">
        <div>
          <div className="ai-support-kicker"><Sparkles size={14} /> DECISION SUPPORT</div>
          <h2 id="ai-support-title">AI that explains the model</h2>
          <p>Translate an incident into reviewable scenario inputs, then ask about the deterministic run.</p>
        </div>
        <span className="ai-support-status"><span /> VERCEL AI GATEWAY</span>
      </div>

      <div className="ai-support-grid">
        <section className="ai-support-tool" aria-labelledby="incident-interpreter-title">
          <div className="ai-tool-heading"><Activity size={15} /><h3 id="incident-interpreter-title">Incident interpreter</h3></div>
          <p className="ai-tool-copy">Describe a hypothetical event. Review the suggested temperature change and asset triggers before applying them.</p>
          <label className="ai-field-label" htmlFor="incident-description">Incident description</label>
          <textarea
            id="incident-description"
            className="ai-textarea"
            value={incident}
            onChange={(event) => setIncident(event.target.value)}
            maxLength={1200}
            placeholder="Example: A power substation fails during a +4°C heatwave."
            rows={3}
          />
          <div className="ai-tool-actions">
            <span>{incident.length}/1,200</span>
            <button type="button" className="ai-primary-button" onClick={() => void interpretIncident()} disabled={isBusy || !incident.trim() || context.nodes.length === 0}>
              <Sparkles size={14} /> {busyAction === "interpret" ? "Interpreting…" : "Interpret incident"}
            </button>
          </div>
          {interpretation && <div className="ai-interpretation" aria-live="polite">
            <div className="ai-interpretation-heading"><b>Suggested inputs</b><span>Review before applying</span></div>
            <div className="ai-suggested-inputs"><span>Heat change <b>+{interpretation.tempDelta}°C</b></span><span>Initial failures <b>{interpretation.failedNodeIds.length}</b></span></div>
            <p>{interpretation.rationale}</p>
            {interpretation.failedNodeIds.length > 0 && <ul>{interpretation.failedNodeIds.map((id) => {
              const node = context.nodes.find((item) => item.id === id);
              return <li key={id}>{node ? `${node.type} · ${node.name}` : id}</li>;
            })}</ul>}
            {interpretation.assumptions.length > 0 && <div className="ai-assumptions"><b>Assumptions to review</b>{interpretation.assumptions.map((assumption, index) => <span key={`${assumption}-${index}`}>{assumption}</span>)}</div>}
            <button type="button" className="ai-apply-button" onClick={applyInterpretation}>Apply to scenario <ArrowRight size={14} /></button>
          </div>}
        </section>

        <section className="ai-support-tool" aria-labelledby="scenario-analyst-title">
          <div className="ai-tool-heading"><MessageCircle size={15} /><h3 id="scenario-analyst-title">Scenario analyst</h3></div>
          <p className="ai-tool-copy">Explanations and briefs use the latest simulation results, data labels, and model assumptions.</p>
          <div className="ai-report-actions">
            <button type="button" className="ai-secondary-button" onClick={() => void generateReport("explain")} disabled={isBusy || !hasSimulation}>
              <Activity size={14} /> {busyAction === "explain" ? "Explaining…" : "Explain this run"}
            </button>
            <button type="button" className="ai-secondary-button" onClick={() => void generateReport("brief")} disabled={isBusy || !hasSimulation}>
              <FileText size={14} /> {busyAction === "brief" ? "Drafting…" : "Emergency brief"}
            </button>
          </div>
          <form className="ai-question-form" onSubmit={(event) => void askQuestion(event)}>
            <label className="ai-field-label" htmlFor="scenario-question">Ask about this scenario</label>
            <div className="ai-question-row">
              <textarea
                id="scenario-question"
                className="ai-textarea ai-question-input"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={handleQuestionKeyDown}
                maxLength={1000}
                placeholder="Why did the hospital appear in the cascade?"
                rows={2}
                disabled={!hasSimulation || isBusy}
              />
              <button type="submit" className="ai-send-button" aria-label="Send scenario question" disabled={!hasSimulation || isBusy || !question.trim()}>
                <Send size={15} />
              </button>
            </div>
            <span className="ai-keyboard-hint">Enter to send · Shift + Enter for a new line</span>
          </form>
          {report && <div className="ai-report-output" aria-live="polite">
            <div><b>{report.title}</b><button type="button" onClick={() => setReport(null)} aria-label="Dismiss AI response">Dismiss</button></div>
            <p>{report.text}</p>
          </div>}
          {!hasSimulation && <div className="ai-empty-note"><CircleHelp size={14} /> Run a deterministic scenario to enable analysis and brief generation.</div>}
        </section>
      </div>

      {error && <div className="ai-error" role="alert">{error}</div>}
      {notice && <div className="ai-notice" role="status">{notice}</div>}
      <p className="ai-support-disclaimer">AI interprets and explains only. Risk, cascade, exposure, and recovery are calculated by the deterministic model. Inputs may be illustrative; review the source notes before using any recommendation.</p>
    </section>
  );
}
