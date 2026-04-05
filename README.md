# Author
- Tache George Sebastian 332CD


# Task 1 - MAC Table

# Design ul ales pentru reprezentare MAC Table + Modul de functionare

- Am folosit un dictionar pentru a lega de fiecare adresa MAC, portul pe care a sosit respectivul pachet. Astfel de fiecare data cand primim un pachet nou, verificam daca adresa mac a sursei se afla deja in tabela noastra mac, daca nu se afla atunci il vom pune in tabela.
- Pentru a trimite pachetul mai departe vom face urmatoarele verificari:
    - Daca adresa mac destinatie este UNICAST (primul octet este impar):
        - Daca stim portul pe care sa trimitem pachetul trimitem pe acolo.
        - Daca nu vom face broadcast pe toate celelalte interfete (Nu si pe cea curenta)
    - Daca adresa mac destinatie nu este Unicast, inseamna ca este MULTICAST si vom face broadcast pe toate celelalte interfete.

# Screenshot uri relevante pentru MAC Table si explicatia lor:

- 1 ping de la host 0 la host 2
    - Se da un ARP request pentru a afla adresa mac a destinatiei si switch 0 / switch 1 / switch 2 vor invata adresa mac a lui host 0 cat si portul pe care a venit. (Toate dau broadcast pentru ca nimeni nu stie adresa adresa MAC a lui host2)
    - Dupa broadcast pachetul ajunge la host 2 care va raspunde inapoi cu un ARP REPLY spre host 0. Switch 1 si Switch 0 deja stiu calea spre host 0 deci nu va mai ajunge in switch 2. Switch 0 si Switch 1 vor invata si ele adresa si portul pe care a venit host 2

- 1 ping de la host 0 la host 4
    - Din nou nu este cunoscuta adresa mac a lui host 4 de tabelele CAM deci va face broadcast peste tot. De data asta nu va mai invata din nou HOST 0 pentru ca deja toate SWITCH urile il cunosc. 
    - In momentul in care pachetul ajunge la host 4 acesta va da REPLY back si se va duce pe drum inapoi, fiecare SWITCH invatat adresa lui mac cat si portul pe care a venit.

- In terminalele switch urilor se pot observa pasii pentru fiecare in parte si cum este modificata tabela CAM a fiecaruia.

## Task 2 - VLAN

# Design ul ales pentru reprezentare VLAN + Modul de functionare

- Pentru acest task vom citi din config ul fiecarui switch datele pentru a sti fiecare legatura ce tip este si care este vlan id ul.
- Vom folosi un dictionar care va contine pentru fiecare interfata 2 key 'type' si 'vid' care reprezinta tipul legaturii (Access sau Trunk) si VLAN id ul respectiv (Un numar sau 'T' daca este trunk).
- Fiecare pachet care este transmis de la Acces la Trunk sau de la Trunk La Trunk va avea adaugat in header un tag. Header ul acesta se va numi 802.1Q, iar tag ul este reprezentat pe 4 octeti. Acest tag il vom numi Poli VLAN tagging si contine urmatoarele:
    - TPID = tag protocol identifier 0x8200 in cazul nostru
    - Tag control information (TCI) care este format din PCP, DEI si VID
    - Priority code point (PCP)
    - Drop eligible indicator (DEI)
    - VLAN Identifier(VID)
- Nu ne intereseaza atat de tare denumirile ci lucrul urmator:
    - VLAN id ul este pe 12 biti iar restul de 4 biti reprezinta VID extins.
    - VID extins reprezinta suma nibble urilor adresei MAC a hostului conectat pe portul respectiv si ne va interesa doar cand avem UNICAST cu destinatie cunoscuta. Aceasta suma va fi calculata conform enuntului. Se va tine cont de overflow si vom face mereu modul 0xF ( 4 biti)
    - Daca destinatia nu este cunoscuta atunci nu ne va interesa acest VID extins si vom verifica doar VLAN id ul sa fie acelasi.
- Acum la modul de rezolvare al task ului 1 vom adauga urmatoarele lucruri:
    - In momentul in care vrem sa transmitem un pachet vrem sa facem urmatoarele verificari:
        - Putem avea 4 cazuri speciale:
            - Access -> Access
                - In cazul acesta verificam daca avem acelasi VLAN id sursa cu vlan id destinatie si trimitem pachetul.
                - Iar daca adresa mac a destinatiei este unicast (primul octet este impar) si stim si destinatia va trebui inainte sa verificam pe langa vlan id si vid extins al sursei cu cel al destinatiei inainte de a trimite pachetul.
            - Access -> Trunk
                - Nu avem nimic de verificat, dar trebuie sa adaugam tag ul la pachet pentru ca merge pe o legatura trunk.
                - Astfel vom crea tagul compus din extended VID al sursei cu vlan ul sursei si l vom pune in felul urmator data[0:12] + tag ul creat + data[12:] restul de data.
            - Trunk -> Access
                - In acest caz stim mereu ca pachetul vine cu un tag pus. Deci vom lua extended VID din cadrul pachetului si pe acesta il vom folosi pentru a verifica cand trimitem pe access. (La Access nu avem pachetul cu tag inclus, deci trebuie sa calculam noi pentru sursa vid extins).
                - Diferenta fata de Access -> Access este ca aici daca trimitem pachetul indiferent ca este unicast cu destinatie cunoscuta sau nu, trebuie sa scoatem tag ul.
            - Trunk -> Trunk
                - Nu ne intereseaza nimic, doar trimitem pachetul mai departe cu aceeasi structura.

# Screenshot uri relevante pentru VLAN si explicatia lor:

- Packet sent successfully:
    - Ping host 0 -> host 2
    - Mai intai se invata adresele MAC atat pentru sursa cat si pentru destinatie (lucru demonstrat la task ul 1 ca functioneaza)
    - Dupa ce adresa destinatie este cunoscuta vom avea UNICAST KNOWN DESTINATION si l vom trimite direct pe path ul corespunzator.
    - Pe masura ce sunt trimise putem observa in terminalele switch urilor:
        - Access -> Trunk trimitem de la host 0 la host2
        - Trunk -> Access primim reply de la host2
    - De asemenea se poate vedea ca avem acelasi SRC_EXTID si DEST_EXTID cat si vlan id urile la fel deci de aceea au fost trimise pachetele. Iar pe wireshark se pot observa pachetele cum au fost trimise cat si cererile de arp pe host2 si ICMP ca a fost primit.

- Pachet sent unsuccessfully:
    - Ping host 0 -> host 3
    - Aceiasi pasi ca mai sus sunt urmati dar putem observa urmatorul lucru:
        - src_extID difera de dest_extID, iar fiind UNICAST KNOWN DESTINATION nu se va trimite pentru ca sunt diferite chiar daca au acelasi vlan id.

## Task 3 - STP

# Design ul ales pentru reprezentare Stari/Roluri + Modul de functionare

- Pentru Task 2 VLAN am specificat ca am un dictionar care contine pentru fiecare interfata key le "type' si 'vid' cu semnificatiile respective. Pentru stp am adaugat inca 2 key la fiecare interfata care reprezinta rolul si starea acesteia. ('role' si 'state')
- Pentru fiecare interfata initial vom avea aceste key 'role' si 'state' initializate cu DP (Designated Port, FORWARDING) pentru ca fiecare switch se va considera ROOT BRIDGE.
- La fiecare secunda vor fi trimise niste pachete HPDU (Hello Protocol Data Units) care nu fac nimic decat sa verifice ca legatura respectiva inca este activa. Acestea au destinatia broadcast si contin ca date un octet 0xff.
- La fiecare 2 secunde vom trimite din fiecare SWITCH catre toate legaturile sale cate un pachet PPDU (Poli Protocol Data Units) utilizate putin mai tarziu pentru a stabiliza topologia (Sa scapam de bucle infinite)
- De fiecare data cand un pachet HPDU este primit il vom dropa pentru ca nu ne ajuta cu nimic, doar am verificat legatura respectiva
- Daca primim un pachet de tip PPDU, se schimba situatia. Vom prelua din pachetul respectiv date referitoare la:
    - Root Bridge ul cunoscut de switch ul respectiv
    - BID ul switch ului respectiv
    - Port Id ul pe care a venit pachetul
    - Costul cunoscut de switch ul respectiv pana la Root Bridge (Cel mai bun cost)
- Cu ajutorul acestor date vom putea determina pentru fiecare SWITCH un Root Bridge global, Root-Port ul, Designated Ports, Blocked Ports dupa conditiile urmatoare:
    - Daca Root Bridge ul vecinului are BID ul mai mic decat al Root Bridge ului meu atunci acela va deveni si pentru mine Root Bridge. Root port va deveni interfata pe care a venit pachetul pentru ca momentan aceea este cea mai rapida cale catre Root Bridge cunoscuta.
    - Daca avem acelasi Root Bridge vom verifica costurile.
        - Daca avem cost mai mic decat vecinul atunci interfata noastra va fi root-port
        - Daca avem acelasi cost atunci ne vom lua dupa BID curent cu BID vecin
            - Cel cu BID mai mic va deveni Root-Port
    - Pentru o interfata diferita de root port ul cunoscut (nu vrem sa l modificam din greseala) facem urmatoarele verificari:
        - Daca switchul curent este defapt Root Bridge, atunci acesta va avea toate interfatele Designated Port.
        - Daca nu este Root Bridge atunci ne vom folosi de regulile din curs pentru a asigna Designated Ports:
            - Daca avem un cost mai mic decat costul vecinului pana la Root Bridge
            - Daca avem costuri egale dar Bid ul mai mic decat BID ul vecinului
            - Daca avem BID uri egale dar avem id port ul mai mic decat al vecinului
        - Daca niciuna dintre conditiile de mai sus nu este indeplinita atunci port ul respectiv trebuie sa fie blocked.
- Dupa ce topologia noastra s a stabilizat, ne putem ocupa de transferul pachetelor intre host uri. Cum functioneaza asta?
    - Pe langa verificarile de la task 1 si task 2 ne va mai interesa ceva:
        - Daca pachetul a venit pe un port Blocked vom dropa pachetul (Celalalt switch va avea Designated Port si nu va sti ca la capatul celalat este Blocked si va trimite, insa noi trebuie sa ne asiguram ca tratam si cazul acesta).
        - Daca portul pe care trimitem este blocked atunci din nou vom dropa, nu avem voie sa trimitem pe un port blocked.
- De asemenea ceva ce nu am specificat este urmatorul lucru:
    - Atat pachetele HDPU cat si PPDU vor fi trimise doar pe porturile care sunt in starea "FORWARDING".
    - Pachetele PPDU pot fi primite pe porturi blocate dar nu si trimise.

# Modul de alegere al valorilor din cadru nespecificate PPDU:
Am cautat site uri care specifica valorile pentru fiecare element din cadrul 802.1D-2004 si le am preluat de acolo pe cele pe care nu le am primit din enunt. Site ul de pe wikipedia spune ca destinatia mac este (01:80:C2:00:00:00). Reprezinta Bridge Group Address si este standardul pentru IEEE 802. Este o adresa multicast STP. Pe cisco.com, a doua referinta, este prezentata configuratia default a STP 802.1D-2004 unde specifica valorile pentru hello time, max age, forward delay. In ceea ce priveste port id am vazut pe wikipedia ca scrie tot port id, si am presupus ca se refera la portul pe care a fost trimit pachetul.
- dest_mac = (01:80:C2:00:00:00)
- max age = 20 seconds
- hello time = 2 seconds
- forward delay = 15 seconds
- port id = portul pe care a fost trimis pachetul PPDU

# Screenshot uri relevante pentru STP si explicatia lor:

- ex3_pachet_trimis_fara_loop:
    - Se poate observa ca avem 4 instante de wireshark pentru switch 0, switch 1, switch 2, legaturile care nu sunt blocate rr-0-1, rr-1-2, rr1-2, host5.
    - A fost dat ping de la host 3 la host 5 (Ping care functioneaza pentru ca avem acelasi vlan si VID extins)
    - In mod normal daca STP nu ar fi fost implementat corect, acest pachet ar fi trebuit sa fie trimis non stop intrucat ar fi intrat in bucla infinita intre switch uri si nu s ar mai fi oprit.
    - In poza respectiva se poate observa ca un singur ICMP ajunge la host5 si intre switch uri nu se vor repeta pachetele niciodata. Deoarece a fost tinut cont de legaturile blocked.
    - In terminal ul switch urilor se poate observa destinatie si sursa pachetelor primite si ca nu se repeta, apar o singura data sau de 2 in functie de calea parcursa.

- ex3_verificare_trimitere_pachet_legatura_blocata:
    - Am dat un ping oarecare pentru a verifica daca ajunge ceva pe legatura 0-2 care este blocata.
    - In imagine pare ca ajunge un broadcast doar pentru ca, asa cum am explicat mai sus, nu stim exact la celalalt capat ce se afla daca este blocked port sau root port. ASa ca daca port ul curent este designated mesajul va fi trimis, insa stim 100% ca la celalalt capat acest mesaj este dropat si nu se va mai tine cont de el si nu se va mai ajunge in loop.
    - Mesajul nu a fost transmis pentru ca au vid extins diferit, dar nu asta ne interesa, ci faptul ca pe legatura 0-2 ajunge un broadcast si motivul pentru care apare.


# Referinte
https://en.wikipedia.org/wiki/Spanning_Tree_Protocol Partea cu Bridge Protocol Data Units
https://www.cisco.com/c/en/us/td/docs/switches/lan/catalyst6500/ios/15-4SY/config_guide/sup6T/15_3_sy_swcg_6T/spanning_tree.pdf?dtid=osscdc000283 Pagina 25-26 Default STP Configuration
