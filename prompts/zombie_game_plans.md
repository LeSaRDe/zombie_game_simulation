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

The current step is to develop the decision-making models, as planned.

**Requirements:**
- You must follow the proposed development plan when developing the decision-making models.
- The development of the models must be consistent with the problem formulation of the Zombie Game Simulation, the ontologies, and the existing implementaiton of the simulation framework. 
- You must not look at any content in the test suite specific to the decision-making models during implementing the models. 
- You must fully consider the efficiency of your implementations, especially the running time. If parallelism techniques, such as GPUs and multitasking, are applicable, you must carefully and rigorously introduce those techniques into the implementations to enhance the efficiency. 
- The implemented models must be able to be integrated into the existing Zombie Game Simualtion Framework smoothly. And, you must explicitly enable choosing the models when running simulations in a friendly way. 
- After the implementation of the models, you must rigorously and comprehensively test the models againts the test suite. Moreover, you must impose integration tests over the entire Zombie Game Simulation Framework with the decision-making models integrated in it.
- You must organize all generated contents for the models reasonably in folders. 
- You must put comments in the code in a reasonable yet concise way so that human reviewers can easily understand your implementation. 
- You must explicitly provide a detailed and friendly explanation of your implementations, such as the architectures of the models, the pipelines for data preparation, modeling training, model testing, hyperparameter tuning, and all other steps, how the models are integrated into the existing Zombie Game Simulation Framework, how to save and load the models, and how to make the models evolve through continuing running simulations. Diagrams and other visualization methods are highly needed. 
- You must summarize your work for this step at the end. 
- If you have questions during the generation, you must ask me before continuing. 


### [SIDE TASK]: Create Presentation Slides for Developing Zombie Game Simulation Framework
In this side task, you must create a set of themed slides for presenting the entire work of developing the Zombie Game Simulation Framework from top to bottom. 

An initial version of the slides has been created, and is in the folder "presentation".

**Requirements:**
- The theme must follow the theme of Misericordia University (MU). A few themed logos for MU can be found in the folder "presentation/images". In general, the color pattern of MU is the combination of blue, gold, and white. You can find those colors from the aforementioned images. You must propose the theme to be implemented.
- We also need to add the Mathematical Science Department into the theme explicitly. You will proposed how to implement this part. 
- The presentation is planned to be around 15-30 minutes. You will determine the number of slides.
- The main motivation and purpose are to demonstrate and let people understand how to practice AI-driven software development in complex projects in a responsible and controlled way. 
- The content must cover the entire development procedure:
  - Problem Formulation: Ensure Human and AI are on the same page about what to be developed.
    - Human: Propose project decription -> AI: Problem formulation -> Human: Review problem formulation
  - Ontology Formalization: Define a bounded scope for all considered concepts and relations in the development.
    - AI: Propose an ontology formalization plan -> Human: Review plan -> AI: Ontology generation and validation
  - Implementation Planning: Ensure the development will follow a determined plan consistent with the problem formulation and the ontology.
    - AI: Propose an implementation plan -> Human: Review plan -> AI: Finalize the plan
  - Test Suite: Create a comprehensive test suite consistent with the problem formulation and the ontology before the implementation.
    - AI: Propose a testing plan -> Human: Review plan -> AI: Implement the test suite
  - Implementation: Concretely implement the framework.
    - AI: Implement the framework following the problem formulation, the ontology, and the implementation plan, without looking at the test suite -> AI: Test the implementation against the test suite, fix issues in failures, and deliver the first version -> Human: Test the implementation from human perspectives, and iterate with AI to refine the implementation.
  - Documentation & Others: Create necessary deliverables to make humans fully understand the entire development procedure and the implementation.
    - AI and Human will create the documents, visualizations, interpretations, and other items in helping humans understand the development and the deliverables, interactively.
  - You may also explain how modern AI models, like you, work in and are trained for software development, in a brief, intuitive, and super friendly way. 
  - If there are other relevant topics you believe should be introduced, if any, you must propose. 
- You must implement the slides using LaTex.
- You must explain a bit more (but not verbose) about how modern AI models are trained and how they work in general.
- You must explain a bit about why AI-driven software development is actully needed in the near future, especially on the point that many tasks become addressable now with AI compared with traditional software development, and why humans cannot be and will not be replaced by AI during software development, especially on the point that Computer Science and related areas are becoming even more important than ever before rather than fading out.

**Issues:**
- The current theme does not look elegant or high-end enough. Rather, it looks mediocre to me. You must refine the theme, including colors, backgrounds, fonts, and layouts. 
- The screenshots of the simulation GUI look rather weirdly outstanding. People could get confused about what those screenshots are supposed to express. You need to make them look more informative and intuitive.
