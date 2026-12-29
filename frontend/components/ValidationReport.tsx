import type { ValidationOut } from "@/lib/types";

/** Mechanical validation report from GET .../validation. Display only; no AI judgement here. */
export function ValidationReport({ report }: { report: ValidationOut }) {
  return (
    <section aria-labelledby="validation-heading" className="validation">
      <h3 id="validation-heading">Validation report</h3>
      <p>
        Result: <strong>{report.passed ? "Passed" : "Not passed"}</strong>
      </p>
      <dl className="stats">
        <div>
          <dt>Rows</dt>
          <dd>{report.row_count}</dd>
        </div>
        <div>
          <dt>Total hours</dt>
          <dd>{report.total_hours}</dd>
        </div>
        <div>
          <dt>Simulation labs</dt>
          <dd>{report.simulation_lab_count}</dd>
        </div>
      </dl>
      {report.warnings.length > 0 ? (
        <ul aria-label="Warnings">
          {report.warnings.map((w, i) => (
            <li key={`${i}-${w}`}>{w}</li>
          ))}
        </ul>
      ) : (
        <p>No warnings.</p>
      )}
    </section>
  );
}
