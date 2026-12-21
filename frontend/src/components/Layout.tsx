import type { ReactNode } from "react";
import type { Section } from "../sections";
import Header from "./Header";
export default function Layout({ active, onChange, children }: { active: Section; onChange: (section: Section) => void; children: ReactNode }) {
  return <div className="shell"><Header active={active} onChange={onChange} /><main className="content" id="main-content">{children}</main></div>;
}
