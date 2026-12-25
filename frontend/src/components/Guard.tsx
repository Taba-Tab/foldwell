/** When a page breaks, it says so and offers a way out. Without this, React would leave an empty screen. */

import { Component, type ReactNode } from 'react'

export class Guard extends Component<{ children: ReactNode }, { isBroken: boolean }> {
  override state = { isBroken: false }

  static getDerivedStateFromError() {
    return { isBroken: true }
  }

  override render() {
    if (!this.state.isBroken) return this.props.children
    return (
      <div className="notice notice-act" role="alert">
        <p><b>This page has stumbled.</b> Everything that was saved is safe. Load the page again, and if it happens twice, please tell us what you did just before.</p>
        <p><button type="button" className="text-button" onClick={() => location.reload()}>Load the page again</button></p>
      </div>
    )
  }
}
