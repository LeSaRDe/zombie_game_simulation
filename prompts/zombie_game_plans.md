# Zombie Game Simulation Framework

## Overview
It is planned to develop an agent-based model framework, named Zombie Game Simulation Framework. In this simulation, multiple humans and zombies, as agents, will be created, each agent may further have a role, e.g., Doctor and Warrior for humans, and Tyrant for zombies. A variety of interactions occur between humans and zombies, including human-human and zombie-zombie interactions. In addition, agents may take some actions according to the local environment they stand in. 

Each agent has a set of attributes, such as a unique ID, its current life value, its status (e.g., LIVE, INFECTED, DEAD, and some others), its position (e.g., x-coordinate and y-coordinate), its sensing range, and others. Agents of different types may also have type-specific or role-specific attributes, such as whether it has medical or fighting skills for humans, and the virulence of a zombie. The state-wise attributes will change along the evolution of the simulation.

More importantly, each agent needs to have a model in the backend to make decisions on taking actions to interact with other agents or the environment. A variety of models may be tested. 

From the simulation perspective, the efficiency is crucial, and thus appropriate parallelism techniques may be needed, especially when the simulation is scaled up. The full evolution of each run of the simulation must be captured and properly stored for subsequent studies. 

Many studies can be proceeded based on the simulation, such as the dynamics of populations, learning optimal decision-making models for different types of agents, counterfactual analysis with external controls, and emergence phenomena, such as emergent group behaviors. 

We will generate an ontology for the simulation first. The ontology describes the Zombie Game at the semantic level without implementations. The ontology will be reviewed and edited until we are satisfied. After that, we implement the simulation framework based on the ontology.


## Tasks

### TASK 1: Build Zombie Game Simulation Ontology
This task has been done. The ontology specifications are stored in the folder "ontology". More specifically, the file "zombie_game_ontology_v0.1.md" provides the ontology written in Markdown. And, formalized ontology specifications are in the folder "ontology/formal_v0.1".



### TASK 2: Implement Zombie Game Simulation Framework

- The implementation plan has done, in files: "prompts/task_2_implementation_plan.md" and "prompts/task_2_action_and_validation_matrix.md".
- The test suite has been created, in the folder: "tests".
- The implementation is finished and tested. The following folders together with files therein are created: "artifacts", "build", "configs", "diagnostics", "docs", "src", "gui", "implementation_checks", "scripts", and "training".

**General Requirements for Issue Resolving, Modification, and Refactoring:**
- For both issues and modification as well as refactoring requests, you must:
  - 1. Comprehensively and rigorously evaluate whether the ontology, fully or partially, needs to be refactored, redefined, or reformalized.
  - 2. If the ontology must be refactored, redefined, or reformalized, you must propose a modification plan, explicitly explaning what changes will be made, and wait for my review and approval before continuing.
  - 3. If the ontology is confirmed to be modified, you must proceed with it rigorously. After the modifications, you must rigorously validate the modified ontology.
  - 4. After the new ontology is successfully created and validated, if any, a new test suite must be provided in accordance with the new ontology, if needed.
  - 5. After the new test suite is successfully created, you start refining the implementation of the Zombie Game Simulation Framework, such as fixing issues and fulfilling modification and refactoring requests. 
  - 6. After the implementation refinement, you must test the new implementation against the new test suite rigorously.

- For each identified issue, you must:
  - 1. Briefly explain the causes
  - 2. Propose an effective solution
  - 3. Rigorously justify why the proposed solution can resolve the issue successfully
  - 4. Explicitly report to me the causes, the proposed solution, and the justification
  - 5. Wait for my approval before continuing

- For each modification and refactoring request, you must:
  - 1. Clarify and understand the task
  - 2. Identify the scopes of affected concepts, relations, components, technical details, and other factors in the problem formualtion, ontology, test suite, and current implementation, respectively.
  - 3. Propose a concrete and detailed plan for the request
  - 4. Rigorously justify why the proposed plan can fulfill the request successfully
  - 5. Explicitly report to me the proposed plan and the justification
  - 6. Wait for my approval before continuing


### TASK 3: Decision-Making Modeling for Humans and Zombies
A concrete Zombie Game Simulation Framework has been implemented in TASK 2. In this task, we concentrate on create decision-making models for humans and zombies respectively.

A proposal for developing decision-making models has been created, in the file: "prompts/task_3_decision_modeling_proposal.md"

A testing plan for the decision-making models to be developed has been created, in files: "prompts/task_3_testing_plan.md" and "prompts/task_3_test_case_matrix.md".

A test suite specific to the decision-making models has been created.

The decision-making models have been implemented and tested.

Two decision-making models have been trained, one for humans, and the other for zombies.

**Requirements:**
- The main purpose of this step is to ensure the pipeline for the model training, tesing, and evaluation with GPU and parallelism technique is so ready.
- For the first non-trivial version of the models, you need to use simulations in moderate sizes to prepare the data. Though, the simulations must be non-trivial enough. Otherwise, many potential issues in training, testing, and evaluation may not be unveiled. 
- You must make sure GPU and related parallelism techniques are fully applied during the training, testing, and evalution. If it is necessary to install new drivers and other third-party libraries to enable GPU and the parallelism techniques, you must explicitly inform me and ask for approvals before continuing. And, you must carefully justify the availability and the actual use of GPU and the parallelism techniques. 
- You must explicitly write a comprehensive guide for the model training, testing, and evaluation, as well as how to save the models, load the models, and enable the models in the Zombie Game Simulation Framework, using the procedures above as a concrete demonstrative example to explain every step. 
- If you have questions during the generation, you must ask me before continuing.


### [SIDE TASK]: Create Presentation Slides for Developing Zombie Game Simulation Framework and Decision-Making Models
In this side task, you must create a set of themed slides for presenting the entire work of developing the Zombie Game Simulation Framework, as well as training the decision-making models, from top to bottom. 

An initial version of the slides has been created, and is in the folder "presentation".

**Requirements:**
- The theme must follow the theme of Misericordia University (MU). A few themed logos for MU can be found in the folder "presentation/images". In general, the color pattern of MU is the combination of blue, gold, and white. You can find those colors from the aforementioned images. You must propose the theme to be implemented. Your design must look elegant and high-end and cool enough.
- We also need to add the Mathematical Science Department into the theme explicitly. You will propose how to implement this part. 
- The presentation is planned to be around 15-30 minutes. You will determine the number of slides.
- The main motivation and purpose are to demonstrate how to practice AI-driven software development and modeling in complex projects in a responsible and controlled way. 
- The major topics of the presentation are as follows. And, you must expand those topics with details and develop slides for them.
  - Why do we need to use AI to develop software and models? Why is AI-driven development is superior to traditional methods?
  - You must briefly explain how modern AI models are created and trained and how they work. This is a very necessary background for people to understand what modern AI is.
  - AI-driven software development and modeling can be challenging due to the facts that AI actually does not understand semantics in human languages, and thus AI may not understand your needs or requirements precisely, and AI may not strictly follow human commands and introduce unexpected items, and AI may produce hallucinations during the generation. 
  - The goal of principled and canonical AI-driven software development and modeling is to enforce a generic healthy, responsible, and controlled development and evolution process. Following this process, humans can keep using AI to develop and evolve responsible software and models without losing control. 
  - AI-driven software development and modeling must be regulated and ruled through principled and canonical control processes, together with some special designs for AI agentic systems. 
  - A general pipeline for AI-driven development is as follows:
    - **Problem formulation**
      - Human and AI collaborate to formulate and formalize the problem to be addressed
    - **Resource collection**
      - Relevant data
      - Literature for knowledge base
      - Other materials for background and scenarios
    - **Knowledge base construction**
      - Construct a credible and trustworthy knowledge base for addressing the problem
    - **Specification definition**
      - Define a closure of concept and relation specifications of the software and/or models to be developed, using verifiable tools, such as ontologies, to validate concepts and relations to be involved in the solution, to ensure no unexpected items will be introduced and to enable backtracking when issues occur.
    - **Implementation**
      - AI will develop the desired software and/or models following the problem formulation, the knowledge base, and the specifications.
    - **Testing and Evaluation**
      - AI-generated software and models will be tested and evaluated against comprehensive test suites generated by AI and/or humans before implementation.
    - **Iteration**
      - Human and AI will keep collaborating to identify and resolve issues in the implementations. 
    - **Evolution**
      - Human and AI will keep collaborating to make the software and models evolve, fulfilling new requirements. 
    - For each step in the pipeline above, a general working cycle is applied:
      - Humans specify and describe requirements using a human language.
      - AI reads the requirements, formulates the requirements, and outputs human-language texts. These text outputs are a representation of the latent statistics inside AI encoding the human input. 
      - Humans review the AI-generated formulation to confirm the semantics in the original requirements has been well encoded inside AI. If misalignment occurs, humans must send AI more inputs to correct what AI encodes, until humans approve the AI-generated formulation. 
      - For some steps, such as Knowledge Base Construction, Implementation, and Testing and Evaluation, humans may also ask AI to generate a plan beforehand, and humans will review the plan until satisfied, and finally send AI commands to actually start the generation. 
  - You must present how the Zombie Game Simulation Framework was created together with me following the above pipeline.
  - You must present how the decision-making models were created and trained together with me following the above pipeline.
- Graphics are highly encouraged in slides to tell stories in a more friendly and accessible way. 
- You must implement the slides using LaTeX.

**Issues:**
- Much better now. Just one more issue: Can you insert some "title" and "separator" slides for each main section and between sections?
- Addressed in the [revised slides](../presentation/framework_and_models/slides.pdf). Section title slides and PDF bookmarks open the four main sections on slides 2, 11, 18 and 28. Slides 10, 17 and 27 connect adjacent sections with a question. The 32-slide presentation has a rehearsal target of 29 minutes 30 seconds.
