import { Route, Routes } from "react-router-dom";
import Footer from "./components/Footer";
import Navbar from "./components/Navbar";
import AdminCertificates from "./pages/AdminCertificates";
import AdminDashboard from "./pages/AdminDashboard";
import Events from "./pages/Events";
import Home from "./pages/Home";
import Register from "./pages/Register";
import Success from "./pages/Success";
import VerifyCertificate from "./pages/VerifyCertificate";

export default function App() {
  return (
    <div className="flex min-h-screen flex-col bg-bg text-slate-900">
      <Navbar />
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/events" element={<Events />} />
          <Route path="/register" element={<Register />} />
          <Route path="/register/:eventSlug" element={<Register />} />
          <Route path="/success" element={<Success />} />
          <Route path="/verify/:id" element={<VerifyCertificate />} />
          <Route path="/admin" element={<AdminDashboard />} />
          <Route path="/admin/certificates" element={<AdminCertificates />} />
          <Route path="*" element={<Home />} />
        </Routes>
      </main>
      <Footer />
    </div>
  );
}
