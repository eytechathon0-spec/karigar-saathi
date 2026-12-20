import { Route, Routes } from "react-router-dom";
import { AssessmentPage } from "./pages/AssessmentPage";
import { HomePage } from "./pages/HomePage";
import { NotFoundPage } from "./pages/NotFoundPage";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/assess" element={<AssessmentPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
