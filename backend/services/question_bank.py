"""Interview questions, with what a good answer covers.

Each point is (what to mention, a pattern that shows it was mentioned). The patterns
find words, not understanding, so feedback says "you did not mention" and never "wrong".
"""

from __future__ import annotations

TECHNICAL = {
    "Python": [
        ("What is the difference between a list and a tuple, and when would you use each?",
         [("lists can be changed and tuples cannot", r"mutab|chang|modif|append"), ("tuples can be dictionary keys because they are hashable", r"hash|key"), ("an example of when to use each", r"\be\.?g|example|such as|when|for instance|coordinat|record")]),
        ("What does a generator do, and why might you use one instead of a list?",
         [("it produces values one at a time with yield", r"yield|one (?:at a time|by one)|lazy|lazily"), ("it saves memory with large data", r"memory|large|big"), ("it can only be gone through once", r"once|exhaust|again")]),
    ],
    "Java": [
        ("What is the difference between == and equals() in Java?",
         [("== compares references for objects", r"referenc|same object|memory|address"), ("equals compares content when it is overridden", r"content|value|overrid"), ("equals and hashCode must be overridden together", r"hash\s?code")]),
        ("How does a HashMap work, and what happens when two keys collide?",
         [("the hash of the key picks a bucket", r"bucket|hash"), ("entries that collide share a bucket, as a list or a tree", r"collision|collide|linked|tree|chain"), ("lookups take constant time on average", r"constant|o\(1\)|fast")]),
    ],
    "JavaScript": [
        ("What is a closure? Give an example of where you would use one.",
         [("a function that remembers the variables around it", r"remember|scope|outer|surround|enclos"), ("a use, such as private state, callbacks or factories", r"private|callback|factory|counter|handler|event")]),
        ("How do promises and async/await handle work that takes time?",
         [("a promise stands for a value that comes later", r"later|future|pending|resolve"), ("await pauses the function without blocking the thread", r"pause|block|event loop|non-blocking"), ("errors are handled with catch or try/catch", r"catch|reject|error")]),
    ],
    "TypeScript": [
        ("What does TypeScript add to JavaScript, and what does it not do?",
         [("types are checked before the code runs", r"compile|build|before|static"), ("the types are gone at run time", r"run\s?time|erase|removed"), ("it catches mistakes and helps the editor", r"mistake|error|bug|editor|autocomplet|refactor")]),
        ("When would you use `unknown` instead of `any`?",
         [("any switches checking off", r"off|no check|disable|skip"), ("unknown must be narrowed before use", r"narrow|check|guard|typeof"), ("data from outside, such as an API", r"api|outside|external|input|json")]),
    ],
    "C++": [
        ("What is RAII, and what problem does it solve?",
         [("a resource belongs to an object's lifetime", r"lifetime|constructor|scope"), ("the destructor releases it", r"destructor|release|free"), ("it prevents leaks, even when there is an exception", r"leak|exception|safe")]),
        ("When would you use unique_ptr, shared_ptr and a raw pointer?",
         [("unique_ptr for one owner", r"one owner|single|sole|unique owner|exclusive|only one"), ("shared_ptr counts references", r"count|shared owner|several|multiple"), ("raw pointers or references when not owning", r"non-?owning|not own|observ|borrow|raw")]),
    ],
    "C": [
        ("What is the difference between the stack and the heap?",
         [("the stack holds local variables and is freed automatically", r"local|automatic|function"), ("the heap is managed with malloc and free", r"malloc|free|manual|dynamic"), ("what goes wrong: leaks, overflow, use after free", r"leak|overflow|dangling|use after")]),
        ("What does the volatile keyword tell the compiler, and where is it needed?",
         [("the value can change outside the program's control", r"change|outside|hardware|interrupt"), ("reads and writes must not be optimised away", r"optimi[sz]|cache|re-?read"), ("memory-mapped registers or interrupt flags", r"register|interrupt|flag|peripheral")]),
    ],
    "C#": [
        ("What is the difference between a class and a struct in C#?",
         [("classes are reference types and structs are value types", r"reference|value type"), ("structs are copied when assigned", r"cop(?:y|ied)"), ("structs suit small values that do not change", r"small|immutab|point")]),
        ("How does async and await work in .NET, and what should you avoid?",
         [("the thread is freed while waiting", r"thread|free|release"), ("it returns a Task", r"task"), ("avoid blocking with .Result or .Wait", r"result|wait\b|block|deadlock")]),
    ],
    "Go": [
        ("How do goroutines and channels work together?",
         [("goroutines are light and run at the same time", r"light|cheap|concurren"), ("channels pass data between them safely", r"pass|send|receive|communicat"), ("what can go wrong, such as deadlocks or leaks", r"deadlock|leak|block|race")]),
        ("How does Go handle errors, and how do you add context to one?",
         [("errors are returned as values", r"return|value"), ("check err and wrap it with %w", r"wrap|%w|fmt|context"), ("errors.Is or errors.As", r"errors\.(?:is|as)|unwrap|compar")]),
    ],
    "Rust": [
        ("What do ownership and borrowing mean in Rust?",
         [("each value has one owner and is dropped with it", r"owner|drop"), ("one mutable or many immutable borrows", r"mutable|immutable|one|many"), ("the compiler prevents data races and use after free", r"compile|race|use after|safe")]),
    ],
    "SQL": [
        ("What is the difference between an INNER JOIN and a LEFT JOIN?",
         [("inner keeps only rows that match on both sides", r"match|both"), ("left keeps every row from the first table, with NULL where nothing matches", r"null|all|every"), ("an example of when you need the left one", r"example|customer|without|missing|no order")]),
        ("A query is slow. How would you find out why, and what might you do?",
         [("look at the plan with EXPLAIN", r"explain|plan"), ("add or use an index", r"index"), ("read less, for example fewer columns or rows", r"fewer|less|select \*|filter|limit|column|row")]),
    ],
    "PostgreSQL": [
        ("What does a transaction guarantee, and when would you need one?",
         [("all of it happens or none of it", r"all|none|atomic|rollback|roll back"), ("others do not see half-finished changes", r"isolat|half|other"), ("an example such as moving money or stock", r"money|transfer|stock|order|payment|example")]),
    ],
    "React": [
        ("When does a React component render again, and how do you avoid doing it too often?",
         [("when its state, props or parent change", r"state|props|parent"), ("memo, useMemo or moving state down", r"memo|move|split|colocat"), ("measure first with the profiler", r"measur|profil|only when")]),
        ("What is useEffect for, and what should you not use it for?",
         [("keeping in step with something outside React", r"outside|external|subscri|fetch|api|timer|synchroni"), ("the dependency array and cleaning up", r"depend|clean"), ("not for values that can be worked out while rendering", r"calculat|deriv|comput|worked out|render")]),
    ],
    "Node.js": [
        ("Node runs JavaScript on one thread. How does it serve many requests at once?",
         [("the event loop", r"event loop"), ("input and output do not block", r"non-?block|not block|async|i/o|wait"), ("heavy calculation does block, so move it out", r"cpu|heavy|worker|block")]),
    ],
    "REST APIs": [
        ("How would you design a REST API for a small online shop?",
         [("addresses named after things, such as /products and /orders", r"resource|noun|/products|/orders|endpoint"), ("the right methods: GET, POST, PUT or PATCH, DELETE", r"\bget\b|\bpost\b|\bput\b|patch|delete"), ("status codes and validation", r"status|40\d|20\d|valid"), ("sign-in, paging or versions", r"auth|token|pag(?:e|ing|ination)|version")]),
        ("What makes a request idempotent, and why does it matter?",
         [("doing it twice has the same effect as once", r"same|twice|repeat|again|more than once"), ("PUT and DELETE are, POST usually is not", r"put|delete|post"), ("safe retries after a failure", r"retr|network|fail|timeout")]),
    ],
    "Git": [
        ("What is the difference between merge and rebase, and when would you avoid rebasing?",
         [("merge keeps both histories with a merge commit", r"merge commit|both|histor"), ("rebase moves commits to make a straight line", r"linear|straight|replay|move|rewrit"), ("do not rebase what others have already pulled", r"shared|public|others|pushed|team")]),
    ],
    "Docker": [
        ("What is the difference between an image and a container?",
         [("the image is the read-only template", r"template|read-?only|blueprint|build"), ("the container is a running instance of it", r"running|instance"), ("data needs a volume to survive", r"volume|persist|lost|surviv")]),
        ("How would you make a Docker image smaller and quicker to build?",
         [("a smaller base image", r"base|alpine|slim|distroless"), ("a multi-stage build", r"multi-?stage"), ("order the layers so that the cache is used", r"layer|cache|order|dockerignore")]),
    ],
    "Kubernetes": [
        ("What is the difference between a pod, a deployment and a service?",
         [("a pod runs one or more containers", r"container"), ("a deployment keeps the right number of pods and updates them", r"replica|number|roll|update|scale"), ("a service gives them one stable address", r"stable|address|network|load|expose|ip\b")]),
    ],
    "Linux": [
        ("A Linux server has become slow. What would you look at, and in which order?",
         [("processor and memory, with top or htop", r"\btop\b|htop|cpu|memory|ram"), ("disk space and activity, with df or iostat", r"\bdf\b|disk|iostat|i/o"), ("the logs, with journalctl or /var/log", r"log|journalctl"), ("what changed recently", r"chang|recent|deploy|update")]),
    ],
    "AWS": [
        ("How would you host a small web application on AWS, and why that way?",
         [("where it runs, such as EC2, ECS, Lambda or Elastic Beanstalk", r"ec2|ecs|lambda|beanstalk|fargate|app runner"), ("where the data is, such as RDS, DynamoDB or S3", r"rds|dynamo|s3|database"), ("permissions with IAM and least privilege", r"iam|permission|least|security group"), ("cost or scaling", r"cost|scal|cheap|free tier")]),
    ],
    "CI/CD": [
        ("What would you put in a CI pipeline for a small web application?",
         [("build and automated tests on every change", r"test|build"), ("style or security checks", r"lint|format|scan|secur|type"), ("deployment, with a way back", r"deploy|release|rollback|roll back|staging")]),
    ],
    "Unit testing": [
        ("What makes a unit test good, and what would you not unit test?",
         [("it is quick, and independent of other tests", r"fast|quick|independen|isolat"), ("it checks behaviour, not how it is written", r"behavio|implementation|outcome|result"), ("edge cases and failures", r"edge|fail|empty|invalid|boundar"), ("not other people's libraries or trivial code", r"librar|framework|trivial|getter|third")]),
    ],
    "Data structures and algorithms": [
        ("You need to find out quickly whether you have seen a value before. Which structure would you use, and what does it cost?",
         [("a hash set", r"hash|\bset\b|dictionary|map"), ("constant time on average", r"o\(1\)|constant"), ("it uses more memory, or a sorted list with binary search as the alternative", r"memory|space|sorted|binary")]),
        ("How would you find the two numbers in a list that add up to a target? Start simple, then improve it.",
         [("two loops, which takes quadratic time", r"o\(n\^?2\)|o\(n²\)|quadratic|nested|two loops|brute"), ("a hash map of what has been seen, in one pass", r"hash|map|set|dictionary"), ("the cost of both", r"o\(n\)|linear|time|space"), ("edge cases, such as duplicates or no answer", r"duplicate|edge|empty|no (?:answer|solution|pair)|same element")]),
    ],
    "Object-oriented programming": [
        ("When would you choose composition over inheritance?",
         [("inheritance ties classes together", r"coupl|tie|tight|fragile"), ("composition builds from parts that can be swapped", r"part|swap|flexib|has-?a|replace"), ("inheritance suits a true is-a relationship", r"is-?a|true|genuine")]),
    ],
    "Machine learning": [
        ("What is overfitting, how do you notice it, and what do you do about it?",
         [("it learns the training data and not the pattern", r"training|memori[sz]|noise|generali[sz]"), ("the gap between training and validation results", r"validation|test set|gap|held"), ("more data, regularisation, a simpler model or early stopping", r"regulari[sz]|more data|simpl|dropout|early|cross")]),
    ],
    "Networking": [
        ("What happens between typing an address into a browser and seeing the page?",
         [("DNS finds the IP address", r"dns"), ("a TCP connection, and TLS for HTTPS", r"tcp|tls|https|handshake"), ("an HTTP request and response", r"http|request|response"), ("the browser reads HTML and fetches the rest", r"html|render|css|script")]),
    ],
    "Active Directory": [
        ("A user cannot sign in. How would you work through it?",
         [("find out exactly what happens and who else is affected", r"ask|message|error|other|anyone|affected"), ("a locked, disabled or expired account or password", r"lock|disabl|expir|password|caps"), ("network, or connection to the domain controller", r"network|domain controller|vpn|connect"), ("write it down and confirm that it is fixed", r"document|ticket|confirm|record|note")]),
    ],
    "Embedded systems": [
        ("What should and should not happen inside an interrupt handler?",
         [("keep it short", r"short|quick|fast|minimal"), ("no blocking, long loops or memory allocation", r"block|loop|malloc|alloc|print|delay"), ("set a flag or queue the work for later", r"flag|queue|defer|main loop|task"), ("shared data needs volatile or protection", r"volatile|atomic|disabl|shared|race")]),
    ],
    "RTOS": [
        ("What is priority inversion, and how can an RTOS deal with it?",
         [("a low priority task holds something that a high one needs", r"low|hold|mutex|lock|wait"), ("a medium priority task then delays both", r"medium|middle|preempt|delay"), ("priority inheritance", r"inherit|ceiling")]),
    ],
    "Kafka": [
        ("Why would you put a message queue such as Kafka between two services?",
         [("they do not need to be up at the same time", r"decoupl|down|independen|same time|async"), ("it absorbs peaks", r"peak|spike|buffer|load"), ("messages can arrive twice or out of order", r"twice|duplicate|order|idempot|at least")]),
    ],
    "Microservices": [
        ("When are microservices a bad idea?",
         [("small teams or new products", r"small|team|new|start"), ("the cost of networks, deployment and monitoring", r"network|deploy|monitor|operat|complex|latency"), ("start as one application and split later", r"monolith|later|split|one app")]),
    ],
    "HTML": [
        ("How do you make a web page usable for people who cannot use a mouse or see the screen?",
         [("the right elements, such as button, label and headings", r"semantic|button|label|heading"), ("everything works with the keyboard, and focus is visible", r"keyboard|tab|focus"), ("text for images, and enough contrast", r"alt|contrast|aria|screen reader")]),
    ],
    "Cybersecurity": [
        ("How does SQL injection work, and how do you prevent it?",
         [("input is run as part of the query", r"input|query|concat"), ("prepared statements or parameters", r"prepared|parameter|bind|orm"), ("least privilege and validation as further layers", r"privilege|validat|sanit|layer")]),
    ],
    "PowerShell": [
        ("How would you use a script to save time on a task that you do every week?",
         [("what the task is and how often it is done", r"week|every|task|report|account|user"), ("check input and handle errors", r"error|try|catch|check|valid|log"), ("test it safely first, for example with -WhatIf", r"test|whatif|dry|safe|backup")]),
    ],
}
SAME_AS = {"C#": "C#", ".NET": "C#", "Bash": "Linux", "Unix": "Linux", "MySQL": "SQL", "SQL Server": "SQL", "FastAPI": "REST APIs", "Django": "Python", "Flask": "Python",
           "Azure": "AWS", "Google Cloud": "AWS", "Jenkins": "CI/CD", "GitHub Actions": "CI/CD", "Test automation": "Unit testing", "Deep learning": "Machine learning",
           "PyTorch": "Machine learning", "TensorFlow": "Machine learning", "scikit-learn": "Machine learning", "Next.js": "React", "CSS": "HTML", "Spring": "Java", "Kotlin": "Java"}

BEHAVIOURAL = {
    "Teamwork": ("Tell me about a time you worked with others to finish something.", r"team|together|colleague|group|we\b|they"),
    "Problem solving": ("Tell me about a difficult problem you solved. How did you work it out?", r"problem|issue|bug|found|cause|solv|fix"),
    "Communication": ("Describe a time you had to explain something technical to someone who was not technical.", r"explain|told|show|understood|simple|example"),
    "Ownership": ("Tell me about something you improved without being asked.", r"noticed|decided|improv|started|idea|myself"),
    "Adaptability": ("Tell me about a time when plans changed. What did you do?", r"chang|new|instead|adapt|different|plan"),
    "Willingness to learn": ("Tell me about something you had to learn quickly.", r"learn|read|practi[cs]|course|document|tutorial|taught"),
    "Attention to detail": ("Tell me about a mistake you made or caught, and what happened next.", r"mistake|error|notic|check|caught|wrong"),
    "Leadership": ("Tell me about a time you took the lead or helped someone else to do well.", r"led|lead|help|organis|taught|mentor|decided"),
    "Organisation": ("Tell me about a time you had several deadlines at once.", r"deadline|priorit|plan|first|list|time"),
}
ALWAYS = ("Problem solving", "Teamwork", "Attention to detail")

PRACTICE = {
    "Data structures and algorithms": ["Arrays and strings with a hash map", "Two pointers and sliding windows", "Trees, breadth first and depth first", "Say the time and memory cost out loud"],
    "SQL": ["Joins on two or three tables", "GROUP BY with HAVING", "A window function such as ROW_NUMBER"], "Python": ["Lists, dictionaries and comprehensions without looking them up", "Write a small function with tests in 20 minutes"],
    "Java": ["Collections, equals and hashCode", "A small class design with tests"], "JavaScript": ["Array methods, closures and promises", "Write debounce from memory"], "C++": ["Vectors, maps and iterators", "A class that owns a resource"],
    "React": ["A form with validation", "A list that loads from an API, with loading and error states"], "Linux": ["Find, filter and count lines in a log with grep, sort and uniq"], "C": ["Pointers, arrays and strings by hand", "Set, clear and test single bits"],
    "Embedded systems": ["Set, clear and test single bits", "A ring buffer"], "Machine learning": ["Split data, train, and explain the metrics you chose"], "REST APIs": ["Sketch an API for a booking system in 15 minutes"],
}
ASK_THEM = ["What would the first three months look like for the person who gets this job?", "How is work reviewed, and who would I learn from?", "What is the team finding difficult at the moment?"]
