import { createRoot } from "react-dom/client"
import "../theme.css"
import "./clinical.css"
import ClinicalWorkspace from "./ClinicalWorkspace"
createRoot(document.getElementById("root")!).render(<ClinicalWorkspace />)
