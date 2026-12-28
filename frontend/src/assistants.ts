import {
  BookOpen, CalendarClock, ClipboardList, HandHelping, ListChecks, Scale, Search, TriangleAlert, UsersRound,
  type LucideIcon,
} from "lucide-react";
import type { View } from "./types";

export interface Help {
  icon: LucideIcon;
  title: string;
  text: string;
  question: string;
}

export interface Assistant {
  title: string;
  intro: string;
  placeholder: string;
  help: Help[];
}

/** An example for each team that uses one of its own tasks. */
const OUTSIDE_HELP: Record<string, string> = {
  "Data engineering": "Give 4 hours of Weekly report queries to Grace Lin from Analytics.",
  Analytics: "Give 4 hours of Sales dashboard to Owen Clarke from Data engineering.",
  "Cloud support": "Give 4 hours of Cloud cost review to Daniel Ortiz from Quality.",
  Quality: "Give 4 hours of Release testing to Owen Clarke from Data engineering.",
};

/** What each person sees before they ask anything: who the assistant is and what it can do for them. */
export function assistantFor(view: View, name: string): Assistant {
  switch (view) {
    case "manager":
      return {
        title: "Plan this week across all teams",
        intro:
          "I check who has too much work and who has room, and I suggest how to share it. Nothing moves until you approve it.",
        placeholder: "Ask about workload, people or skills",
        help: [
          {
            icon: Search,
            title: "See who is overloaded",
            text: "Find people with too much work, and people who have room.",
            question: "Who is overloaded this week, and who has room?",
          },
          {
            icon: Scale,
            title: "Balance the week",
            text: "Get a full plan that respects skills and hours, ready for your approval.",
            question: "Balance this week's workload and send the changes for my approval.",
          },
          {
            icon: CalendarClock,
            title: "Finish urgent work sooner",
            text: "Pass work from office to office as each day starts.",
            question: "How can we finish the month end load fix faster?",
          },
          {
            icon: TriangleAlert,
            title: "Find skill gaps",
            text: "See where no one has the skill or the time.",
            question: "Which skill are we short of this week?",
          },
        ],
      };
    case "lead":
      return {
        title: `Plan the ${name} team`,
        intro: "I can show how busy your team is, suggest moves inside it and ask the resource manager for help.",
        placeholder: "Ask about your team's workload",
        help: [
          {
            icon: UsersRound,
            title: "Check my team",
            text: "See each person's hours and what they are working on.",
            question: "How busy is my team this week?",
          },
          {
            icon: HandHelping,
            title: "Get help from another team",
            text: "I'll tell you what is allowed and send the request.",
            question: OUTSIDE_HELP[name] ?? "Can I get help from another team this week?",
          },
        ],
      };
    case "member":
      return {
        title: name ? `Hello, ${name.split(" ")[0]}` : "Hello",
        intro: "I can show your week, explain your handovers and tell your team lead when you have too much work.",
        placeholder: "Ask about your week",
        help: [
          {
            icon: ClipboardList,
            title: "See my week",
            text: "Your hours, your tasks and your time away.",
            question: "What does my week look like?",
          },
          {
            icon: HandHelping,
            title: "Tell my lead I need help",
            text: "I'll write a short message using your real hours.",
            question: "I have too much work this week. Please tell my team lead.",
          },
          {
            icon: ListChecks,
            title: "Check my handovers",
            text: "Work that is coming to you from another office.",
            question: "Is anyone handing work over to me this week?",
          },
          {
            icon: BookOpen,
            title: "Ask how planning works",
            text: "Answers come from the approved guides, with sources.",
            question: "Are my hours used to judge my performance?",
          },
        ],
      };
  }
}
