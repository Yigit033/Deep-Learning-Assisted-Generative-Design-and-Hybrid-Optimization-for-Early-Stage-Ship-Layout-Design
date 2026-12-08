import {Component} from "react";
import type {ReactNode} from "react";
export class StudioBoundary extends Component<{children:ReactNode},{failed:boolean}>{
 state={failed:false};
 static getDerivedStateFromError(){return {failed:true}}
 render(){return this.state.failed?<main className="studio-panel" role="alert"><h1>Workspace could not render</h1><p>Saved calculation bundles remain on disk. Reload to reconnect; unsaved draft edits may be lost.</p><button onClick={()=>window.location.reload()}>Reload workspace</button></main>:this.props.children}
}
