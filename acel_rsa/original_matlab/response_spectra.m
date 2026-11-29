function[T,Spa,Spv,Sd,Sa,Sv]=response_spectra(aceleracion_GAL,dt,damp,Tmin,Tmax)
% Respuesta en el tiempo de un sistema de un grado de libertad
% por el M?todo de Newmark's
%       m*a(t) + 2??*v(t) + K*d(t) = -m*a_g (t) => p
%Ejemplo
% [T,Spa,Spv,Sd,Sa,Sv]=newmark(aceleracion_g,dt,0.05,4)
%% Check variables
if exist('dt','var') == 0
    dt = 0.02;
end
if exist('damp','var') == 0
    damp = 0.05;
end
% Tmin = 0.02;
if exist('Tmin','var') == 0
    Tmin = 0.02;
end
%% parameters for Newmark's method
uo = 0;
vo = 0;
gamma= 0.5;
m = 1;              %then c and k are in terms of damping and natural period
    
if dt > .005  % 5%
    beta = 1/4;
else beta = 1/6;
end
%convert from g to cm/s^2
Ax_g=aceleracion_GAL;
p = -m*Ax_g;
%% (Chopra, 2011)
% average acceleration method gamma = 0.5, beta = .25,
% linear acceleration method
% gamma = 0.5
% beta = 1/6.
% Average acceleration method is unconditionally stable,
% but less accurate.
% Linear acceleration method is stable
% for dt/T < 0.551 but more accurate
T_LF = Tmax;%Low_F^-1; %lowest usable frequency = 1/max period
T_HF = Tmin; %highest usable frequency = 1/min period
deltaT=0.05;
% T = (10.^linspace(log10(T_HF),log10(T_LF),200))';
T = T_HF:deltaT:T_LF;
%% Formulacion
% u = desplazamiento
% u? = velocidad
% u?? = aceleracion
%
% du = desplazamiento
% du? = velocidad
% du?? = aceleracion
nT = length(T);
ls = length(Ax_g);
Sd = zeros(nT,1);%max displacement
Sv = zeros(nT,1);%max Velocity
Sa = zeros(nT,1);%max aceleration
% 
Spd = zeros(nT,1);%Pseudo Displacement
Spv = zeros(nT,1);%Pseudo Velocity
Spa = zeros(nT,1);%Pseudo Aceleration
%% Ejecucion
for j=1:nT
%     fn = 1/T(j);
    wn = 2*pi/T(j);
    k = m*wn^2;
    c = 2*m*wn*damp;
    
    u = zeros(ls,1); %oscillator starting from rest
    udot = zeros(ls,1);%pre-allocate for speed
    uddot = zeros(ls,1);%pre-allocate for acc
    
    du = zeros(ls-1,1);
    dudot = zeros(ls-1,1);
    duddot = zeros(ls-1,1);
    
    uddot(1) = (p(1)-c*vo-k*uo)/m;
    khat = k+gamma/beta/dt*c+m/beta/dt^2;
    a = m/beta/dt+gamma*c/beta;
    b = 1/2/beta*m+dt*(gamma/2/beta-1)*c;
    
    
    for i = 1:ls-1
        
        du(i) = (p(i+1)-p(i)+a*udot(i)+b*uddot(i))/khat;
        dudot(i) = gamma*du(i)/beta/dt-gamma*udot(i)/beta+dt*(1-gamma/2/beta)*uddot(i);
        duddot(i) = du(i)/beta/dt^2-udot(i)/beta/dt-uddot(i)/2/beta;
        
        u(i+1) = u(i)+du(i);
        udot(i+1) = udot(i)+dudot(i);
        uddot(i+1) = uddot(i)+duddot(i);
        
    end
    
    Sd(j) = max(abs(u));%max displacement for every period T (cm)
    Sv(j) = max(abs(udot));
    Sa(j) = max(abs(uddot));
% Pseudospectral quantities
% Sa = ?*Sv = ?^2Sd
% Sv = Sa/? = Sa*T/2? = ?*Sd = 2*pi*Sd/T
% Sa = ?^2*Sd ? ?^2=Sa/Sd
Spd(j) = Sd(j); %displacement in cm
Spv(j) = 2*pi*Spd(j)./T(j);%pseudo velocity in cm/s
Spa(j) = 2*pi*Spv(j)./T(j)/1;%pseudo acceleration in GAL
end
%% Simplified Empirical Relations to Construct Elastic Design Spectrum
% ?a= SAmax/PGA
% ?v= SVmax/vgmax
% ?d= SDmax/dgmax
%
% %% Observaciones
% Joyner and Boore (1982) --
% SV at 5%viscous damping.
%
% log Sv (cm/sec) = ? + ?(M-6) + ? (?-6) 2 - ? log r + b*r +cS
%
% -Simple form, but imprecise definition of soil conditions and small number of ground motions considered.
% -Period extend to 4 seconds.
% -Damping = 5% only
%
% Boore, Joyner and Fumal (1997) -
% SV at 5% damping
%
% log Sv (cm/sec) = b1 + b2 (M-6) + b3 (M-6) 2 + b4r + b5 logr + b6 GB + b7 GC
%
% where r = [d 2 + h 2] 1/2 and terms are defined on slide 6-14, and a table of period specific coefficients in cited reference.
% Note:
% -Larger or random component
% -Periods ? 2 seconds
% -Damping = 5% only
%% Construction of N-H Spectrum
% CEE 227 - Earthquake Engineering U.C. Berkeley Spring 2009
% Short period range(less than
% 0.03 sec): SA=agmax
%
% Amplified acceleration range
% ( T equal and somewhat
% greater than 0.16 sec):
% Constant SA = ?aagmax
%
% Intermediate Period Range -
% Constant SV = ?vvgmax
%
% Long Period Range -
% Constant SD = ?ddgmax
%
% Very long period Range -
% Constant SD = dgmax
%
% Note:
%
% SSa = 2*pi*Sv/T;
% SSv = SSa/wn;      %(constant SV proportional to 1/T on conventional SA versus T plot)
% %SSd = 4*(pi^2)*(SSa/T^2);
% SSd = SSa/wn^2;    %(constant SD proportional to 1/T 2 on conventional SA versus T plot)
end
