// Screen text, following the Official Practice Exam wording but describing the real exam's behaviour
// (timed break, timed section order), which is what the sims copy.

const nextNote = (name: string) => `<p>Click <b>Next</b> to begin the ${name} section.</p>`

export const INSTRUCTIONS: Record<string, string> = {
  MIX: `<h1 class="ex-centre-title">Mixed Practice Instructions</h1>
<p>Questions from the sections you chose come in a mixed order. A Reading Comprehension passage or Multi-Source Reasoning set still appears as a whole, its questions one after another.</p>
<p>The calculator is available on Data Insights questions only, as in the exam.</p>
<p>The set ends when it reaches the number of questions you chose, when the time cap runs out, or when you click <b>Save for Later</b>.</p>
<p>Click <b>Next</b> to begin.</p>`,
  Q: `<h1 class="ex-centre-title">Quantitative Reasoning Instructions</h1>
<p>You are about to start the Quantitative Reasoning section of the exam. You will have <b>45 minutes</b> to complete this section, including reviewing and editing answers.</p>
<p>In this section, you will be presented with <b>21 questions</b>.</p>
<p>For each <b>Problem Solving</b> question, solve the problem and select the best of the answer choices given.</p>
<p>For <b>all</b> questions in the Quantitative section you may assume the following.</p>
<p><u>Numbers</u>: All numbers used are real numbers.</p>
<p><u>Figures</u>:</p>
<ul><li>For problem solving questions, figures are drawn as accurately as possible. Exceptions will be clearly noted.</li>
<li>Lines shown as straight are straight, and lines that appear jagged are also straight.</li></ul>
${nextNote('Quantitative Reasoning')}`,
  V: `<h1 class="ex-centre-title">Verbal Reasoning Instructions</h1>
<p>You are about to start the Verbal Reasoning section of the exam. You will have <b>45 minutes</b> to complete this section, including reviewing and editing answers.</p>
<p>In this section, you will be presented with <b>23 questions</b>.</p>
<p>There are two types of questions in the Verbal section: Critical Reasoning and Reading Comprehension.</p>
<p>For each question, select the best answer of the choices given.</p>
<p>Each of the <b>Critical Reasoning</b> questions is based on a short argument, a set of statements, or a plan of action.</p>
<p>Each of the <b>Reading Comprehension</b> questions is based on the content of a passage. After reading the passage, answer all questions pertaining to it on the basis of what is <b>stated</b> or <b>implied</b> in the passage.</p>
${nextNote('Verbal Reasoning')}`,
  DI: `<h1 class="ex-centre-title">Data Insights Instructions</h1>
<p>You are about to start the Data Insights section of the exam. You will have <b>45 minutes</b> to complete this section, including reviewing and editing answers.</p>
<p>In this section, you will be presented with <b>20 questions</b>.</p>
<p>You will be permitted to use a calculator in this section only. To access the calculator, click the calculator icon at the top of the screen.</p>
<p>Several question types are used in Data Insights. Some require use of both quantitative and verbal skills. Some involve use of graphics, tables, or text material. For each question, review the text, graphic, or text material provided and respond to the task that is presented.</p>
<p><b>Multi-source Reasoning.</b> Click on the tabs and examine all the relevant information from text, charts, and tables to answer the questions.</p>
<p><b>Table Analysis.</b> A table is to be analysed to find whether answer statements are accurate.</p>
<p><b>Graphics Interpretation.</b> Interpret a graph or graphical image and select the option from a drop-down list to accurately complete response statements.</p>
<p><b>Two-part Analysis.</b> A two-component task is presented for a solution, with answer options provided in a two-column table format.</p>
<p><b>Data Sufficiency.</b> Each problem consists of a question and two statements, labelled (1) and (2). Using these data and your knowledge of mathematics and everyday facts, decide whether the data are sufficient to answer the question.</p>
${nextNote('Data Insights')}`,
}

export const BREAK_OFFER = `<h1 class="ex-centre-title">Optional Break</h1>
<p>You have the option to now take an optional break of up to 10 minutes.</p>
<p>If you exceed the allotted break time, the exam continues automatically. If you do not take this break, your exam will continue. <b>If you take this break, you will not have the option to take a break after the next section.</b></p>
<p>If you are using a physical whiteboard, erase it now.</p>
<p>If you want to take this break, click Begin Break.</p>`

export const BREAK_ON = `<p>Your break has started. When the time below runs out, the exam continues with the next section's instructions.</p>
<p>Click Continue to end your break early.</p>`
