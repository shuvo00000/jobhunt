"""Agents that do multi-step work, and the orchestrator that runs them.

tools         what an agent can do. Each agent is given only the tools on its own list
agents        the five agents: what each is for, its input, its output and its steps
workflows     which agents run, in which order, and where a person has to decide
orchestrator  running workflows: state, retries, logs, restarts and approvals
scheduler     starting workflows at set times

No agent applies for a job, sends anything, or changes an application. Where one
thinks that something should change, it asks, and a person says yes or no.
"""
