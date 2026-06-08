import { Nav } from "@/components/ui/Nav";
import { Hero } from "@/components/sections/Hero";
import { Problem } from "@/components/sections/Problem";
import { Data } from "@/components/sections/Data";
import { Models } from "@/components/sections/Models";
import { LivePredictions } from "@/components/sections/LivePredictions";
import { SmartLights } from "@/components/sections/SmartLights";
import { Results } from "@/components/sections/Results";
import { Team } from "@/components/sections/Team";

export default function Home() {
  return (
    <>
      <Nav />
      <main>
        <Hero />
        <Divider />
        <Problem />
        <Divider />
        <Data />
        <Divider />
        <Models />
        <Divider />
        <LivePredictions />
        <Divider />
        <SmartLights />
        <Divider />
        <Results />
        <Divider />
        <Team />
      </main>
    </>
  );
}

function Divider() {
  return (
    <div className="mx-auto h-px w-full max-w-6xl bg-gradient-to-r from-transparent via-white/8 to-transparent" />
  );
}
