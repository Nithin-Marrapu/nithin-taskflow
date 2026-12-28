/**
 * Stops one broken part of the screen from taking down the whole app.
 * If anything inside throws while drawing, this shows a small message instead,
 * and the rest of the page keeps working.
 *
 * (Error boundaries must be class components: React has no hook for this.)
 */
import { Component } from "react";

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }

  // Called by React when a child throws: switch to the fallback.
  static getDerivedStateFromError() {
    return { failed: true };
  }

  // Log the details for developers (visible in the browser console).
  componentDidCatch(error, info) {
    console.error("Part of the page crashed:", error, info.componentStack);
  }

  render() {
    if (this.state.failed) {
      return this.props.fallback ?? null;
    }
    return this.props.children;
  }
}
