import { Component } from 'react'

/** If something inside cannot be drawn, shows a message there instead of emptying the whole page. */
export default class Guard extends Component {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <p className="notice bad" role="alert">
        {this.props.what} could not be shown. <button type="button" className="plain" onClick={() => location.reload()}>Reload the page</button>
      </p>
    )
  }
}
