import { Component } from "react";
import { AlertTriangle, RefreshCcw } from "lucide-react";

export class CostControlErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch() {
    // Never copy record values or exception details into a customer console.
    console.error("Cost Control rendering failed.");
  }

  recover = () => {
    this.setState({ error: null });
    window.history.replaceState({}, "", "/cost-control");
    window.location.reload();
  };

  render() {
    if (!this.state.error) return this.props.children;

    return (
      <main className="cost-control-recovery ui" role="alert">
        <section className="cost-control-recovery-card">
          <span className="cost-control-state-icon"><AlertTriangle size={22} /></span>
          <p className="cost-control-eyebrow mono">SAFE RECOVERY</p>
          <h1 className="disp">Cost Control could not display this page</h1>
          <p>
            Return to the Cost Control overview and refresh the record to confirm
            its latest saved state. Contact your administrator if the problem continues.
          </p>
          <button className="primary-button" type="button" onClick={this.recover}>
            <RefreshCcw size={15} /> Return to Cost Control
          </button>
        </section>
      </main>
    );
  }
}
