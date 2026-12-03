import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button } from "./ui";
type Props = { children: ReactNode };
type State = { error: Error | null; resetKey: number };
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null, resetKey: 0 };
  static getDerivedStateFromError(error: Error): State {
    return { error, resetKey: 0 };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("SignAI UI error", error, info);
  }
  reset = () =>
    this.setState(({ resetKey }) => ({ error: null, resetKey: resetKey + 1 }));
  render() {
    if (this.state.error)
      return (
        <main className="error-page" role="alert" aria-live="assertive">
          <h1>Something went wrong</h1>
          <p>
            SignAI could not render this view. Your camera and saved data were
            not changed.
          </p>
          <Button onClick={this.reset}>Retry</Button>
        </main>
      );
    return <div key={this.state.resetKey}>{this.props.children}</div>;
  }
}
